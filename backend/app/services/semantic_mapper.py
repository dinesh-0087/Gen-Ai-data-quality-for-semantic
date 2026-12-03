from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd
from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef, XSD


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip())
    return cleaned.strip("_") or "item"


def convert_structured_to_rdf(
    file_path: Path,
    fmt: str,
    *,
    base_uri: str = "http://semanticdq.org/resource/",
    entity_class: str = "Record",
    subject_column: str | None = None,
    predicate_map: dict[str, str] | None = None,
    type_column: str | None = None,
    relationship_mappings: list[dict[str, str]] | None = None,
) -> tuple[str, int, dict[str, Any]]:
    """
    Explicit user-driven semantic mapping from CSV/Excel/JSON to RDF Turtle.
    Normal CSVs are NEVER automatically treated as semantic data without mapping.
    """
    if fmt == "csv":
        df = pd.read_csv(file_path)
    elif fmt == "xlsx":
        df = pd.read_excel(file_path, engine="openpyxl")
    elif fmt == "xls":
        df = pd.read_excel(file_path)
    else:
        import json

        raw = json.loads(file_path.read_text(encoding="utf-8"))
        df = pd.json_normalize(raw if isinstance(raw, list) else [raw])

    if not base_uri.endswith(("/", "#")):
        base_uri = base_uri + "/"

    ns = Namespace(base_uri)
    onto = Namespace(base_uri + "ontology#")

    g = Graph()
    g.bind("res", ns)
    g.bind("onto", onto)
    g.bind("rdfs", RDFS)

    class_uri = onto[_slug(entity_class)]
    g.add((class_uri, RDF.type, RDFS.Class))

    pred_map = predicate_map or {}
    rel_map = {r["column"]: r for r in (relationship_mappings or []) if r.get("column")}

    for idx, row in df.iterrows():
        subj_raw = str(row[subject_column]).strip() if subject_column and subject_column in df.columns and pd.notna(row[subject_column]) else f"{_slug(entity_class)}_{idx + 1}"
        subj_uri = ns[_slug(subj_raw)]

        row_type = class_uri
        if type_column and type_column in df.columns and pd.notna(row[type_column]):
            row_type = onto[_slug(str(row[type_column]))]
            g.add((row_type, RDF.type, RDFS.Class))
        g.add((subj_uri, RDF.type, row_type))
        g.add((subj_uri, RDFS.label, Literal(subj_raw)))

        for col in df.columns:
            if col == subject_column or col == type_column:
                continue
            val = row[col]
            if pd.isna(val) or str(val).strip() == "":
                continue
            pred_name = _slug(pred_map.get(col, col))
            pred_uri = onto[pred_name]

            if col in rel_map:
                target_prefix = rel_map[col].get("target_class", "Entity")
                target_uri = ns[f"{_slug(target_prefix)}_{_slug(str(val))}"]
                target_cls = onto[_slug(target_prefix)]
                g.add((target_cls, RDF.type, RDFS.Class))
                g.add((target_uri, RDF.type, target_cls))
                g.add((target_uri, RDFS.label, Literal(str(val).strip())))
                g.add((subj_uri, pred_uri, target_uri))
            else:
                if isinstance(val, bool):
                    lit = Literal(val, datatype=XSD.boolean)
                elif isinstance(val, int):
                    lit = Literal(val, datatype=XSD.integer)
                elif isinstance(val, float):
                    lit = Literal(val, datatype=XSD.decimal)
                else:
                    lit = Literal(str(val).strip())
                g.add((subj_uri, pred_uri, lit))

    turtle_text = g.serialize(format="turtle")
    summary = {
        "rows_mapped": int(len(df)),
        "triples_generated": len(g),
        "base_uri": base_uri,
        "entity_class": str(class_uri),
    }
    return turtle_text, len(g), summary
