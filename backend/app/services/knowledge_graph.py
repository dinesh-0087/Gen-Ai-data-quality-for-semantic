from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef

from ..config import settings
from ..db import db_session, row_to_dict, utc_now
from .profiler import _load_structured_dataframe, profile_dataset_file


def _local_name(uri_or_str: str) -> str:
    if "#" in uri_or_str:
        return uri_or_str.rsplit("#", 1)[-1]
    return uri_or_str.rstrip("/").rsplit("/", 1)[-1]


def _slug(val: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", val.strip()).strip("_") or "node"


def build_knowledge_graph_for_dataset(
    dataset: dict[str, Any],
    file_path: Path,
) -> dict[str, Any]:
    category = dataset["file_category"]
    fmt = dataset["file_format"]
    source_name = dataset["original_filename"]

    g = Graph()
    EX = Namespace("http://semanticdq.org/resource/")
    ONTO = Namespace("http://semanticdq.org/ontology#")
    g.bind("res", EX)
    g.bind("onto", ONTO)
    g.bind("rdfs", RDFS)

    entities_meta: dict[str, dict[str, Any]] = {}
    relationships: list[dict[str, Any]] = []

    def ensure_entity(
        uri: str,
        label: str,
        entity_type: str,
        evidence: str,
        *,
        is_ai: bool = False,
        confidence: float | None = None,
        status: str = "VERIFIED_FROM_SOURCE",
    ) -> None:
        if uri not in entities_meta:
            entities_meta[uri] = {
                "uri": uri,
                "label": label,
                "entity_type": entity_type,
                "properties": {},
                "provenance_source": source_name,
                "provenance_evidence": evidence[:300],
                "is_ai_generated": is_ai,
                "ai_confidence": confidence,
                "validation_status": status,
            }

    if category == "SEMANTIC" or fmt == "jsonld":
        rdf_fmt = {"rdf": "xml", "owl": "xml", "ttl": "turtle", "nt": "nt", "jsonld": "json-ld"}[fmt]
        g.parse(str(file_path), format=rdf_fmt)
        for s in set(g.subjects()):
            if not isinstance(s, URIRef):
                continue
            types = [str(o) for o in g.objects(s, RDF.type)]
            etype = _local_name(types[0]) if types else "UntypedResource"
            labels = [str(o) for o in g.objects(s, RDFS.label)]
            lbl = labels[0] if labels else _local_name(str(s))
            ensure_entity(str(s), lbl, etype, f"RDF subject <{s}> in {source_name}")
            for p, o in g.predicate_objects(s):
                if p in (RDF.type, RDFS.label):
                    continue
                if isinstance(o, Literal):
                    entities_meta[str(s)]["properties"][_local_name(str(p))] = str(o)
                elif isinstance(o, URIRef):
                    o_types = [str(t) for t in g.objects(o, RDF.type)]
                    o_lbls = [str(l) for l in g.objects(o, RDFS.label)]
                    ensure_entity(
                        str(o),
                        o_lbls[0] if o_lbls else _local_name(str(o)),
                        _local_name(o_types[0]) if o_types else "ReferencedEntity",
                        f"Referenced by <{s}> via <{p}>",
                    )
                    relationships.append({
                        "source_uri": str(s),
                        "target_uri": str(o),
                        "predicate_uri": str(p),
                        "predicate_label": _local_name(str(p)),
                        "provenance_source": source_name,
                        "provenance_evidence": f"Explicit triple: <{s}> <{p}> <{o}>",
                        "is_ai_generated": False,
                        "ai_confidence": 1.0,
                        "validation_status": "VERIFIED_FROM_SOURCE",
                    })

    elif category == "STRUCTURED":
        df = _load_structured_dataframe(file_path, fmt)
        id_col = next((c for c in df.columns if str(c).lower() in ("id", "name", "title", "entity", "email")), df.columns[0] if len(df.columns) else None)
        rel_cols = [c for c in df.columns if any(k in str(c).lower() for k in ("company", "org", "department", "city", "category", "type", "parent", "manager"))]

        for idx, row in df.head(250).iterrows():
            subj_val = str(row[id_col]).strip() if id_col and pd.notna(row[id_col]) else f"Row_{idx + 1}"
            subj_uri = str(EX[_slug(f"row_{idx + 1}_{subj_val}")])
            ensure_entity(subj_uri, subj_val, "StructuredRecord", f"Row {idx + 1} in {source_name}")
            g.add((URIRef(subj_uri), RDF.type, ONTO.StructuredRecord))
            g.add((URIRef(subj_uri), RDFS.label, Literal(subj_val)))

            for col in df.columns:
                val = row[col]
                if pd.isna(val) or str(val).strip() == "":
                    continue
                val_s = str(val).strip()
                if col in rel_cols:
                    tgt_uri = str(EX[_slug(f"{col}_{val_s}")])
                    ensure_entity(tgt_uri, val_s, _slug(str(col)).title(), f"Column '{col}' value in row {idx + 1}")
                    g.add((URIRef(tgt_uri), RDF.type, ONTO[_slug(str(col)).title()]))
                    g.add((URIRef(tgt_uri), RDFS.label, Literal(val_s)))
                    pred_uri = str(ONTO[_slug(f"has_{col}")])
                    g.add((URIRef(subj_uri), URIRef(pred_uri), URIRef(tgt_uri)))
                    relationships.append({
                        "source_uri": subj_uri,
                        "target_uri": tgt_uri,
                        "predicate_uri": pred_uri,
                        "predicate_label": f"has_{col}",
                        "provenance_source": source_name,
                        "provenance_evidence": f"Row {idx + 1}: {col} = '{val_s}'",
                        "is_ai_generated": False,
                        "ai_confidence": 1.0,
                        "validation_status": "VERIFIED_FROM_SOURCE",
                    })
                else:
                    entities_meta[subj_uri]["properties"][str(col)] = val_s
                    g.add((URIRef(subj_uri), ONTO[_slug(str(col))], Literal(val_s)))

    elif category == "DOCUMENT":
        prof = profile_dataset_file(file_path, "DOCUMENT", fmt)
        text = prof.get("extracted_text") or ""
        doc_uri = str(EX[_slug(f"doc_{dataset['id'][:8]}")])
        ensure_entity(doc_uri, source_name, "Document", f"Uploaded document {source_name}")
        g.add((URIRef(doc_uri), RDF.type, ONTO.Document))
        g.add((URIRef(doc_uri), RDFS.label, Literal(source_name)))

        # Deterministic NLP-style proper noun / email / URL entity extraction
        emails = sorted(set(re.findall(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", text)))[:25]
        proper_phrases = sorted(set(re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b", text)))[:30]

        for em in emails:
            e_uri = str(EX[_slug(f"email_{em}")])
            ensure_entity(e_uri, em, "ContactEmail", f"Extracted from {source_name}")
            g.add((URIRef(e_uri), RDF.type, ONTO.ContactEmail))
            g.add((URIRef(e_uri), RDFS.label, Literal(em)))
            relationships.append({
                "source_uri": doc_uri,
                "target_uri": e_uri,
                "predicate_uri": str(ONTO.mentionsEmail),
                "predicate_label": "mentionsEmail",
                "provenance_source": source_name,
                "provenance_evidence": f"Matched email '{em}' in document text",
                "is_ai_generated": False,
                "ai_confidence": 0.98,
                "validation_status": "VERIFIED_FROM_SOURCE",
            })

        for ph in proper_phrases:
            p_uri = str(EX[_slug(f"concept_{ph}")])
            ensure_entity(
                p_uri,
                ph,
                "ExtractedEntity",
                f"Named phrase '{ph}' in {source_name}",
                is_ai=True,
                confidence=0.72,
                status="AI_SUGGESTED_UNVERIFIED",
            )
            g.add((URIRef(p_uri), RDF.type, ONTO.ExtractedEntity))
            g.add((URIRef(p_uri), RDFS.label, Literal(ph)))
            relationships.append({
                "source_uri": doc_uri,
                "target_uri": p_uri,
                "predicate_uri": str(ONTO.mentionsEntity),
                "predicate_label": "mentionsEntity",
                "provenance_source": source_name,
                "provenance_evidence": f"Phrase match '{ph}' in document text",
                "is_ai_generated": True,
                "ai_confidence": 0.72,
                "validation_status": "AI_SUGGESTED_UNVERIFIED",
            })
    else:
        # Media provenance node
        media_uri = str(EX[_slug(f"media_{dataset['id'][:8]}")])
        ensure_entity(media_uri, source_name, f"{category.title()}Asset", f"Media metadata for {source_name}")
        g.add((URIRef(media_uri), RDF.type, ONTO[category.title()]))
        g.add((URIRef(media_uri), RDFS.label, Literal(source_name)))

    # --- Graph Quality Checks: Duplicate Entities, Missing Relationships, Conflicting Relationships ---
    label_groups: dict[str, list[str]] = defaultdict(list)
    for uri, ent in entities_meta.items():
        label_groups[ent["label"].strip().lower()].append(uri)

    duplicate_count = 0
    for lbl, uris in label_groups.items():
        if len(uris) > 1:
            duplicate_count += len(uris) - 1
            for u in uris:
                entities_meta[u]["validation_status"] = "DUPLICATE_CANDIDATE"

    connected_uris = set()
    for rel in relationships:
        connected_uris.add(rel["source_uri"])
        connected_uris.add(rel["target_uri"])
    isolated_uris = [u for u in entities_meta if u not in connected_uris]

    # Conflicting relationships: same source + same predicate pointing to >1 target for single-valued hints
    functional_preds = {str(p) for p in g.subjects(RDF.type, OWL.FunctionalProperty)}
    sp_targets: dict[tuple[str, str], set[str]] = defaultdict(set)
    for rel in relationships:
        sp_targets[(rel["source_uri"], rel["predicate_uri"])].add(rel["target_uri"])

    conflict_count = 0
    for rel in relationships:
        targets = sp_targets[(rel["source_uri"], rel["predicate_uri"])]
        if rel["predicate_uri"] in functional_preds and len(targets) > 1:
            rel["validation_status"] = "CONFLICTING"
            conflict_count += 1

    turtle_str = g.serialize(format="turtle")

    # Optional Apache Jena Fuseki sync if configured
    fuseki_synced = False
    if settings.fuseki_endpoint:
        try:
            resp = httpx.post(
                f"{settings.fuseki_endpoint.rstrip('/')}/data?graph=urn:dq:{dataset['id']}",
                content=turtle_str.encode("utf-8"),
                headers={"Content-Type": "text/turtle"},
                timeout=8.0,
            )
            fuseki_synced = resp.status_code < 300
        except Exception:
            fuseki_synced = False

    quality_report = {
        "triple_count": len(g),
        "entity_count": len(entities_meta),
        "relationship_count": len(relationships),
        "duplicate_entities_detected": duplicate_count,
        "missing_relationships_detected": len(isolated_uris),
        "conflicting_relationships_detected": conflict_count,
        "isolated_entity_uris": isolated_uris[:20],
        "fuseki_synced": fuseki_synced,
    }

    # Persist Knowledge Graph + Entities + Relationships
    graph_id = str(uuid.uuid4())
    now = utc_now()
    uri_to_entity_id: dict[str, str] = {}

    with db_session() as conn:
        conn.execute("DELETE FROM knowledge_graphs WHERE dataset_id = ?", (dataset["id"],))
        conn.execute(
            """
            INSERT INTO knowledge_graphs (
                id, dataset_id, owner_id, triple_count, entity_count, relationship_count,
                duplicate_entities_detected, missing_relationships_detected, conflicting_relationships_detected,
                rdf_turtle, quality_report, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                graph_id,
                dataset["id"],
                dataset["owner_id"],
                len(g),
                len(entities_meta),
                len(relationships),
                duplicate_count,
                len(isolated_uris),
                conflict_count,
                turtle_str,
                json.dumps(quality_report),
                now,
                now,
            ),
        )
        for uri, ent in entities_meta.items():
            eid = str(uuid.uuid4())
            uri_to_entity_id[uri] = eid
            conn.execute(
                """
                INSERT INTO graph_entities (
                    id, graph_id, owner_id, uri, label, entity_type, properties,
                    provenance_source, provenance_evidence, is_ai_generated, ai_confidence, validation_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid,
                    graph_id,
                    dataset["owner_id"],
                    ent["uri"],
                    ent["label"],
                    ent["entity_type"],
                    json.dumps(ent["properties"]),
                    ent["provenance_source"],
                    ent["provenance_evidence"],
                    1 if ent["is_ai_generated"] else 0,
                    ent["ai_confidence"],
                    ent["validation_status"],
                ),
            )
        for rel in relationships:
            src_id = uri_to_entity_id.get(rel["source_uri"])
            tgt_id = uri_to_entity_id.get(rel["target_uri"])
            if not src_id or not tgt_id:
                continue
            conn.execute(
                """
                INSERT INTO graph_relationships (
                    id, graph_id, owner_id, source_entity_id, target_entity_id,
                    predicate_uri, predicate_label, provenance_source, provenance_evidence,
                    is_ai_generated, ai_confidence, validation_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    graph_id,
                    dataset["owner_id"],
                    src_id,
                    tgt_id,
                    rel["predicate_uri"],
                    rel["predicate_label"],
                    rel["provenance_source"],
                    rel["provenance_evidence"],
                    1 if rel["is_ai_generated"] else 0,
                    rel["ai_confidence"],
                    rel["validation_status"],
                ),
            )

    return get_knowledge_graph_by_dataset(dataset["id"])  # type: ignore[return-value]


def get_knowledge_graph_by_dataset(dataset_id: str) -> dict[str, Any] | None:
    with db_session() as conn:
        kg = row_to_dict(conn.execute("SELECT * FROM knowledge_graphs WHERE dataset_id = ?", (dataset_id,)).fetchone())
        if not kg:
            return None
        entities = [dict(r) for r in conn.execute("SELECT * FROM graph_entities WHERE graph_id = ?", (kg["id"],)).fetchall()]
        rels = [dict(r) for r in conn.execute("SELECT * FROM graph_relationships WHERE graph_id = ?", (kg["id"],)).fetchall()]
    for e in entities:
        e["properties"] = json.loads(e.get("properties") or "{}")
        e["is_ai_generated"] = bool(e["is_ai_generated"])
    for r in rels:
        r["is_ai_generated"] = bool(r["is_ai_generated"])
    kg["quality_report"] = json.loads(kg.get("quality_report") or "{}")
    return {"graph": kg, "entities": entities, "relationships": rels}
