from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd
from pyshacl import validate as shacl_validate
from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef, XSD

from ..db import db_session, row_to_dict, utc_now
from .profiler import _load_structured_dataframe, is_real_numeric_series, profile_dataset_file, safe_float_series

QUALITY_DIMENSIONS = [
    "Completeness",
    "Accuracy",
    "Consistency",
    "Uniqueness",
    "Validity",
    "Timeliness",
    "Semantic consistency",
    "Ontology conformance",
    "Relationship integrity",
]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9\-\s()]{7,18}$")
SEVERITY_PENALTIES = {"CRITICAL": 18.0, "HIGH": 10.0, "MEDIUM": 5.0, "LOW": 2.0}

DEFAULT_SHACL_SHAPES = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

<#TypedResourceLabelShape>
    a sh:NodeShape ;
    sh:targetSubjectsOf rdf:type ;
    sh:property [
        sh:path rdfs:label ;
        sh:minCount 1 ;
        sh:severity sh:Violation ;
        sh:message "Typed RDF resource is missing an rdfs:label property." ;
    ] .
"""


def _make_issue(
    dimension: str,
    severity: str,
    rule_id: str,
    affected_location: str,
    affected_count: int,
    issue_description: str,
    sample_value: str = "",
    suggested_action: str = "",
    auto_repairable: bool = False,
) -> dict[str, Any]:
    return {
        "dimension": dimension,
        "severity": severity,
        "rule_id": rule_id,
        "affected_location": affected_location,
        "affected_count": max(1, int(affected_count)),
        "issue_description": issue_description,
        "sample_value": sample_value[:300],
        "suggested_action": suggested_action,
        "auto_repairable": auto_repairable,
    }


def _compute_dimension_scores(issues: list[dict[str, Any]], applicable_dims: set[str]) -> tuple[dict[str, float | None], float]:
    scores: dict[str, float | None] = {}
    penalties: dict[str, float] = defaultdict(float)
    for iss in issues:
        dim = iss["dimension"]
        sev = iss["severity"]
        # Scale penalty mildly by affected count (capped per rule) so large tables don't collapse trivially
        weight = SEVERITY_PENALTIES.get(sev, 4.0) * (1.0 + min(iss["affected_count"] - 1, 10) * 0.15)
        penalties[dim] += weight

    active_scores: list[float] = []
    for dim in QUALITY_DIMENSIONS:
        if dim not in applicable_dims:
            scores[dim] = None
            continue
        val = round(max(0.0, 100.0 - penalties.get(dim, 0.0)), 2)
        scores[dim] = val
        active_scores.append(val)

    overall = round(sum(active_scores) / len(active_scores), 2) if active_scores else 100.0
    return scores, overall


def _assess_structured(file_path: Path, fmt: str) -> dict[str, Any]:
    df = _load_structured_dataframe(file_path, fmt)
    issues: list[dict[str, Any]] = []
    rules = [
        "STRUCT_COMPLETENESS_MISSING",
        "STRUCT_UNIQUENESS_DUPLICATE_ROWS",
        "STRUCT_VALIDITY_EMAIL_DATE",
        "STRUCT_ACCURACY_IQR_OUTLIERS",
        "STRUCT_CONSISTENCY_CASE_WHITESPACE",
        "STRUCT_TIMELINESS_FUTURE_OR_STALE_DATES",
    ]
    applicable = {"Completeness", "Accuracy", "Consistency", "Uniqueness", "Validity", "Timeliness"}

    total_rows = len(df)
    if total_rows == 0:
        issues.append(_make_issue("Completeness", "CRITICAL", "STRUCT_EMPTY_DATASET", "table", 1, "Dataset contains zero records.", "", "Provide non-empty structured data."))
        dim_scores, overall = _compute_dimension_scores(issues, applicable)
        return {"issues": issues, "dimension_scores": dim_scores, "overall_score": overall, "rules_executed": rules, "shacl_conforms": None, "shacl_report": None}

    # 1. Duplicate rows (handle unhashable nested dicts/lists from JSON cleanly)
    try:
        dup_count = int(df.duplicated().sum())
    except TypeError:
        dup_count = int(df.astype(str).duplicated().sum())
    if dup_count > 0:
        issues.append(
            _make_issue(
                "Uniqueness",
                "HIGH" if dup_count > 1 else "MEDIUM",
                "STRUCT_UNIQUENESS_DUPLICATE_ROWS",
                "rows",
                dup_count,
                f"Detected {dup_count} exact duplicate row(s).",
                "",
                "Deduplicate exact duplicate records while preserving provenance.",
                auto_repairable=True,
            )
        )

    for col in df.columns:
        s = df[col]
        col_str = str(col)
        col_low = col_str.lower()

        # 2. Missing values
        missing_mask = s.isna() | (s.astype(str).str.strip() == "")
        missing_cnt = int(missing_mask.sum())
        if missing_cnt > 0:
            sev = "HIGH" if (missing_cnt / total_rows) >= 0.25 else "MEDIUM"
            issues.append(
                _make_issue(
                    "Completeness",
                    sev,
                    "STRUCT_COMPLETENESS_MISSING",
                    f"column:{col_str}",
                    missing_cnt,
                    f"Column '{col_str}' has {missing_cnt} missing/blank value(s) ({round(missing_cnt / total_rows * 100, 1)}%).",
                    "",
                    "Apply justified imputation or flag unresolved missing values without fabricating facts.",
                    auto_repairable=is_real_numeric_series(s),
                )
            )

        non_null = s[~missing_mask]
        if non_null.empty:
            continue

        # 3. Whitespace / casing inconsistency in string columns
        if pd.api.types.is_string_dtype(s) or s.dtype == object:
            vals = non_null.astype(str)
            ws_issues = int((vals != vals.str.strip()).sum() + vals.str.contains(r"\s{2,}", regex=True).sum())
            if ws_issues > 0:
                issues.append(
                    _make_issue(
                        "Consistency",
                        "LOW",
                        "STRUCT_CONSISTENCY_CASE_WHITESPACE",
                        f"column:{col_str}",
                        ws_issues,
                        f"Column '{col_str}' contains leading/trailing or repeated whitespace in {ws_issues} cell(s).",
                        str(vals.iloc[0]),
                        "Normalize whitespace formatting.",
                        auto_repairable=True,
                    )
                )

            # Case inconsistency on categorical columns (low cardinality)
            if 1 < vals.str.strip().nunique() <= 20:
                lowered = vals.str.strip().str.lower().nunique()
                raw_unique = vals.str.strip().nunique()
                if raw_unique > lowered:
                    issues.append(
                        _make_issue(
                            "Consistency",
                            "MEDIUM",
                            "STRUCT_CONSISTENCY_CASE_VARIANT",
                            f"column:{col_str}",
                            raw_unique - lowered,
                            f"Column '{col_str}' has inconsistent capitalization for identical categories.",
                            ", ".join(vals.unique()[:4]),
                            "Standardize categorical casing.",
                            auto_repairable=True,
                        )
                    )

        # 4. Email / Phone / Date validity & Timeliness
        if "email" in col_low:
            bad = [str(v) for v in non_null if not EMAIL_RE.match(str(v).strip())]
            if bad:
                issues.append(
                    _make_issue(
                        "Validity",
                        "HIGH",
                        "STRUCT_VALIDITY_EMAIL_DATE",
                        f"column:{col_str}",
                        len(bad),
                        f"Column '{col_str}' contains {len(bad)} invalid email format(s).",
                        bad[0],
                        "Flag invalid email addresses for manual verification (cannot fabricate emails).",
                        auto_repairable=False,
                    )
                )
        elif "phone" in col_low or "mobile" in col_low:
            bad = [str(v) for v in non_null if not PHONE_RE.match(str(v).strip())]
            if bad:
                issues.append(
                    _make_issue(
                        "Validity",
                        "MEDIUM",
                        "STRUCT_VALIDITY_PHONE",
                        f"column:{col_str}",
                        len(bad),
                        f"Column '{col_str}' has {len(bad)} malformed phone number(s).",
                        bad[0],
                        "Normalize or flag malformed phone values.",
                        auto_repairable=False,
                    )
                )
        elif "date" in col_low or "updated" in col_low or "created" in col_low:
            parsed = pd.to_datetime(non_null, errors="coerce", utc=True)
            bad_dates = int(parsed.isna().sum())
            if bad_dates > 0:
                issues.append(
                    _make_issue(
                        "Validity",
                        "HIGH",
                        "STRUCT_VALIDITY_EMAIL_DATE",
                        f"column:{col_str}",
                        bad_dates,
                        f"Column '{col_str}' contains {bad_dates} unparseable date value(s).",
                        str(non_null[parsed.isna()].iloc[0]),
                        "Standardize valid dates to ISO-8601 and flag invalid strings.",
                        auto_repairable=True,
                    )
                )
            valid_dates = parsed.dropna()
            if not valid_dates.empty:
                now_utc = pd.Timestamp.now(tz="UTC")
                future_cnt = int((valid_dates > now_utc + pd.Timedelta(days=1)).sum())
                if future_cnt > 0:
                    issues.append(
                        _make_issue(
                            "Timeliness",
                            "MEDIUM",
                            "STRUCT_TIMELINESS_FUTURE_OR_STALE_DATES",
                            f"column:{col_str}",
                            future_cnt,
                            f"Column '{col_str}' has {future_cnt} timestamp(s) in the future.",
                            str(valid_dates[valid_dates > now_utc].iloc[0]),
                            "Verify future timestamps against event clock.",
                        )
                    )

        # 5. Numeric IQR outliers (strictly finite non-boolean numeric series)
        num_vals = safe_float_series(non_null)
        if len(num_vals) >= 4:
            q1, q3 = float(num_vals.quantile(0.25)), float(num_vals.quantile(0.75))
            iqr = q3 - q1
            if iqr > 0:
                outliers = num_vals[(num_vals < q1 - 1.5 * iqr) | (num_vals > q3 + 1.5 * iqr)]
                if len(outliers) > 0:
                    issues.append(
                        _make_issue(
                            "Accuracy",
                            "MEDIUM",
                            "STRUCT_ACCURACY_IQR_OUTLIERS",
                            f"column:{col_str}",
                            len(outliers),
                            f"Column '{col_str}' contains {len(outliers)} statistical IQR outlier(s).",
                            str(outliers.iloc[0]),
                            "Review numeric outliers before downstream aggregation.",
                        )
                    )

    dim_scores, overall = _compute_dimension_scores(issues, applicable)
    return {
        "issues": issues,
        "dimension_scores": dim_scores,
        "overall_score": overall,
        "rules_executed": rules,
        "shacl_conforms": None,
        "shacl_report": None,
    }


def _assess_semantic(file_path: Path, fmt: str, custom_shacl: str | None = None) -> dict[str, Any]:
    rdf_fmt = {"rdf": "xml", "owl": "xml", "ttl": "turtle", "nt": "nt", "jsonld": "json-ld"}[fmt]
    g = Graph()
    g.parse(str(file_path), format=rdf_fmt)

    issues: list[dict[str, Any]] = []
    rules = [
        "SEM_REQUIRED_TYPE_OR_LABEL",
        "SEM_DOMAIN_RANGE_CONFORMANCE",
        "SEM_BROKEN_RELATIONSHIP_DANGLING_URI",
        "SEM_DUPLICATE_ENTITY_LABELS",
        "SEM_CONFLICTING_FUNCTIONAL_VALUES",
        "SEM_ONTOLOGY_DISJOINTNESS",
        "SEM_SHACL_CONSTRAINT_VALIDATION",
    ]
    applicable = {
        "Completeness",
        "Consistency",
        "Uniqueness",
        "Validity",
        "Semantic consistency",
        "Ontology conformance",
        "Relationship integrity",
    }

    subjects = set(g.subjects())
    typed_subjects = set(g.subjects(RDF.type, None))
    untyped = [s for s in subjects if isinstance(s, URIRef) and s not in typed_subjects and (s, RDFS.subClassOf, None) not in g]
    # Exclude ontology class/property definitions themselves
    defined_classes = set(g.subjects(RDF.type, RDFS.Class)) | set(g.subjects(RDF.type, OWL.Class))
    defined_props = set(g.subjects(RDF.type, RDF.Property)) | set(g.subjects(RDF.type, OWL.ObjectProperty)) | set(g.subjects(RDF.type, OWL.DatatypeProperty))
    untyped = [s for s in untyped if s not in defined_classes and s not in defined_props]

    if untyped:
        issues.append(
            _make_issue(
                "Ontology conformance",
                "HIGH",
                "SEM_REQUIRED_TYPE_OR_LABEL",
                "rdf:type",
                len(untyped),
                f"{len(untyped)} entity URI(s) lack an rdf:type declaration.",
                str(untyped[0]),
                "Assign explicit rdf:type class assertions where deterministically derivable.",
                auto_repairable=True,
            )
        )

    # Missing rdfs:label on typed instances
    missing_labels = [
        s
        for s in typed_subjects
        if isinstance(s, URIRef) and s not in defined_classes and s not in defined_props and not list(g.objects(s, RDFS.label))
    ]
    if missing_labels:
        issues.append(
            _make_issue(
                "Completeness",
                "MEDIUM",
                "SEM_REQUIRED_TYPE_OR_LABEL",
                "rdfs:label",
                len(missing_labels),
                f"{len(missing_labels)} typed entity(ies) lack rdfs:label.",
                str(missing_labels[0]),
                "Synthesize readable rdfs:label from URI fragment if unambiguous.",
                auto_repairable=True,
            )
        )

    # Broken relationships: ObjectProperty or non-RDF-namespace URI objects that have zero outgoing triples (dangling references)
    local_ns_prefixes = {str(ns) for prefix, ns in g.namespaces() if prefix not in ("rdf", "rdfs", "owl", "xsd")}
    dangling = []
    for s, p, o in g:
        if isinstance(o, URIRef) and p not in (RDF.type, RDFS.subClassOf, OWL.imports, RDFS.domain, RDFS.range, OWL.disjointWith):
            if any(str(o).startswith(pref) for pref in local_ns_prefixes) and (o, None, None) not in g:
                dangling.append((s, p, o))
    if dangling:
        issues.append(
            _make_issue(
                "Relationship integrity",
                "HIGH",
                "SEM_BROKEN_RELATIONSHIP_DANGLING_URI",
                str(dangling[0][1]),
                len(dangling),
                f"Detected {len(dangling)} broken/dangling entity reference(s) pointing to undefined target URIs.",
                f"{dangling[0][0]} -> {dangling[0][2]}",
                "Define stub entity metadata or verify referenced entity URI.",
                auto_repairable=False,
            )
        )

    # Domain & Range checks from ontology declarations inside graph
    for prop in defined_props:
        domains = set(g.objects(prop, RDFS.domain))
        ranges = set(g.objects(prop, RDFS.range))
        for s, _, o in g.triples((None, prop, None)):
            if domains:
                s_types = set(g.objects(s, RDF.type))
                if s_types and not (s_types & domains):
                    issues.append(
                        _make_issue(
                            "Ontology conformance",
                            "HIGH",
                            "SEM_DOMAIN_RANGE_CONFORMANCE",
                            str(prop),
                            1,
                            f"Subject {s} uses {prop} with type(s) {[str(t) for t in s_types]} violating rdfs:domain {[str(d) for d in domains]}.",
                            str(s),
                            "Align subject rdf:type or predicate domain.",
                        )
                    )
            if ranges and isinstance(o, URIRef):
                o_types = set(g.objects(o, RDF.type))
                if o_types and not (o_types & ranges):
                    issues.append(
                        _make_issue(
                            "Ontology conformance",
                            "HIGH",
                            "SEM_DOMAIN_RANGE_CONFORMANCE",
                            str(prop),
                            1,
                            f"Object {o} for {prop} violates rdfs:range {[str(r) for r in ranges]}.",
                            str(o),
                            "Correct target entity type or predicate range.",
                        )
                    )
            if ranges and any(str(r).startswith(str(XSD)) for r in ranges) and isinstance(o, Literal):
                if o.datatype and o.datatype not in ranges:
                    issues.append(
                        _make_issue(
                            "Validity",
                            "MEDIUM",
                            "SEM_DOMAIN_RANGE_CONFORMANCE",
                            str(prop),
                            1,
                            f"Literal '{o}' has datatype {o.datatype} violating expected XSD range.",
                            str(o),
                            "Cast literal to ontology datatype.",
                            auto_repairable=True,
                        )
                    )

    # Duplicate entities (same normalized rdfs:label across distinct URIs)
    label_to_uris: dict[str, set[str]] = defaultdict(set)
    for s, _, o in g.triples((None, RDFS.label, None)):
        label_to_uris[str(o).strip().lower()].add(str(s))
    dup_labels = {lbl: uris for lbl, uris in label_to_uris.items() if len(uris) > 1}
    if dup_labels:
        first_lbl, first_uris = next(iter(dup_labels.items()))
        issues.append(
            _make_issue(
                "Uniqueness",
                "MEDIUM",
                "SEM_DUPLICATE_ENTITY_LABELS",
                "rdfs:label",
                len(dup_labels),
                f"Detected {len(dup_labels)} duplicate entity label(s) shared across multiple URIs (e.g. '{first_lbl}').",
                ", ".join(sorted(first_uris)[:3]),
                "Review and consolidate duplicate entities via owl:sameAs or canonical merge.",
            )
        )

    # Conflicting entity info: FunctionalProperty or single-valued predicates having conflicting values
    functional_props = set(g.subjects(RDF.type, OWL.FunctionalProperty))
    for fp in functional_props:
        for s in subjects:
            vals = list(g.objects(s, fp))
            if len(set(vals)) > 1:
                issues.append(
                    _make_issue(
                        "Semantic consistency",
                        "CRITICAL",
                        "SEM_CONFLICTING_FUNCTIONAL_VALUES",
                        str(fp),
                        1,
                        f"Entity {s} has conflicting values for functional property {fp}: {[str(v) for v in vals]}.",
                        str(vals[0]),
                        "Resolve conflicting assertion manually using authoritative source.",
                    )
                )

    # Disjoint class conflict
    for c1, _, c2 in g.triples((None, OWL.disjointWith, None)):
        for s in typed_subjects:
            types = set(g.objects(s, RDF.type))
            if c1 in types and c2 in types:
                issues.append(
                    _make_issue(
                        "Semantic consistency",
                        "CRITICAL",
                        "SEM_ONTOLOGY_DISJOINTNESS",
                        str(s),
                        1,
                        f"Entity {s} is typed as both disjoint classes {c1} and {c2}.",
                        str(s),
                        "Remove contradicting rdf:type assertion.",
                    )
                )

    # pySHACL validation
    shapes_ttl = custom_shacl.strip() if custom_shacl and custom_shacl.strip() else DEFAULT_SHACL_SHAPES
    shacl_conforms = True
    shacl_report_text = ""
    try:
        sh_g = Graph()
        sh_g.parse(data=shapes_ttl, format="turtle")
        conforms, results_graph, results_text = shacl_validate(g, shacl_graph=sh_g, abort_on_first=False, allow_infos=True, allow_warnings=True)
        shacl_conforms = bool(conforms)
        shacl_report_text = str(results_text)
        if not conforms:
            SH = Namespace("http://www.w3.org/ns/shacl#")
            violations = list(results_graph.subjects(RDF.type, SH.ValidationResult))
            issues.append(
                _make_issue(
                    "Ontology conformance",
                    "HIGH",
                    "SEM_SHACL_CONSTRAINT_VALIDATION",
                    "SHACL",
                    max(1, len(violations)),
                    f"SHACL validation reported {max(1, len(violations))} constraint violation(s).",
                    shacl_report_text[:250],
                    "Inspect SHACL constraint report and repair missing/invalid properties.",
                )
            )
    except Exception as exc:
        shacl_conforms = False
        shacl_report_text = f"SHACL execution error: {exc}"
        issues.append(
            _make_issue(
                "Validity",
                "HIGH",
                "SEM_SHACL_CONSTRAINT_VALIDATION",
                "SHACL",
                1,
                f"SHACL validation failed to parse shapes: {exc}",
            )
        )

    dim_scores, overall = _compute_dimension_scores(issues, applicable)
    return {
        "issues": issues,
        "dimension_scores": dim_scores,
        "overall_score": overall,
        "rules_executed": rules,
        "shacl_conforms": shacl_conforms,
        "shacl_report": shacl_report_text,
    }


def _assess_document(file_path: Path, fmt: str) -> dict[str, Any]:
    prof = profile_dataset_file(file_path, "DOCUMENT", fmt)
    text = prof.get("extracted_text") or ""
    summary = prof.get("profile_summary") or {}
    issues: list[dict[str, Any]] = []
    applicable = {"Completeness", "Consistency", "Uniqueness", "Validity"}
    rules = ["DOC_NON_EMPTY_TEXT", "DOC_DUPLICATE_LINES", "DOC_WHITESPACE_FORMATTING", "DOC_ENCODING_ARTIFACTS"]

    if summary.get("word_count", 0) == 0:
        issues.append(_make_issue("Completeness", "CRITICAL", "DOC_NON_EMPTY_TEXT", "document", 1, "No extractable text found in document.", "", "Perform OCR or verify scanned pages."))
    dup_lines = int(summary.get("duplicate_lines", 0))
    if dup_lines > 0:
        issues.append(_make_issue("Uniqueness", "LOW", "DOC_DUPLICATE_LINES", "lines", dup_lines, f"Detected {dup_lines} duplicate non-empty line(s).", "", "Remove redundant duplicate lines.", auto_repairable=True))

    multi_spaces = len(re.findall(r"[^\S\r\n]{2,}", text))
    if multi_spaces > 3:
        issues.append(_make_issue("Consistency", "LOW", "DOC_WHITESPACE_FORMATTING", "formatting", multi_spaces, f"Found {multi_spaces} irregular multi-space formatting occurrences.", "", "Standardize spacing and line breaks.", auto_repairable=True))

    if "\ufffd" in text:
        cnt = text.count("\ufffd")
        issues.append(_make_issue("Validity", "MEDIUM", "DOC_ENCODING_ARTIFACTS", "encoding", cnt, f"Found {cnt} Unicode replacement character(s) indicating encoding corruption.", "\ufffd"))

    dim_scores, overall = _compute_dimension_scores(issues, applicable)
    return {"issues": issues, "dimension_scores": dim_scores, "overall_score": overall, "rules_executed": rules, "shacl_conforms": None, "shacl_report": None}


def _assess_image(file_path: Path, fmt: str) -> dict[str, Any]:
    prof = profile_dataset_file(file_path, "IMAGE", fmt)
    specs = prof.get("media_specs") or {}
    issues: list[dict[str, Any]] = []
    applicable = {"Accuracy", "Consistency", "Validity"}
    rules = ["IMG_RESOLUTION_CHECK", "IMG_BLUR_LAPLACIAN", "IMG_NOISE_SIGMA", "IMG_EXPOSURE_CONTRAST"]

    w, h = specs.get("width", 0), specs.get("height", 0)
    if w < 320 or h < 240:
        issues.append(_make_issue("Accuracy", "MEDIUM", "IMG_RESOLUTION_CHECK", f"{w}x{h}", 1, f"Low resolution image ({w}x{h}).", f"{w}x{h}", "Upscale image carefully using OpenCV/Real-ESRGAN.", auto_repairable=True))
    if specs.get("sharpness_laplacian_var", 1000) < 60.0:
        issues.append(_make_issue("Accuracy", "HIGH", "IMG_BLUR_LAPLACIAN", "sharpness", 1, f"Image appears blurry (Laplacian variance={specs.get('sharpness_laplacian_var')}).", "", "Apply sharpening and deblurring filter.", auto_repairable=True))
    if specs.get("estimated_noise_sigma", 0.0) > 10.0:
        issues.append(_make_issue("Consistency", "MEDIUM", "IMG_NOISE_SIGMA", "noise", 1, f"Elevated sensor/compression noise (sigma={specs.get('estimated_noise_sigma')}).", "", "Apply non-local means denoising.", auto_repairable=True))
    brightness = specs.get("mean_brightness", 128)
    contrast = specs.get("contrast_std", 50)
    if brightness < 55 or brightness > 215:
        issues.append(_make_issue("Consistency", "MEDIUM", "IMG_EXPOSURE_CONTRAST", "brightness", 1, f"Suboptimal brightness level ({brightness}/255).", "", "Apply adaptive brightness & CLAHE contrast correction.", auto_repairable=True))
    if contrast < 28:
        issues.append(_make_issue("Consistency", "LOW", "IMG_EXPOSURE_CONTRAST", "contrast", 1, f"Low dynamic contrast (std={contrast}).", "", "Enhance local contrast with CLAHE.", auto_repairable=True))

    dim_scores, overall = _compute_dimension_scores(issues, applicable)
    return {"issues": issues, "dimension_scores": dim_scores, "overall_score": overall, "rules_executed": rules, "shacl_conforms": None, "shacl_report": None}


def _assess_audio(file_path: Path, fmt: str) -> dict[str, Any]:
    prof = profile_dataset_file(file_path, "AUDIO", fmt)
    specs = prof.get("media_specs") or {}
    issues: list[dict[str, Any]] = []
    applicable = {"Accuracy", "Consistency", "Validity"}
    rules = ["AUD_SAMPLE_RATE", "AUD_CLIPPING", "AUD_LOW_LEVEL_OR_SILENCE"]

    sr = specs.get("sample_rate") or 0
    if sr and sr < 16000:
        issues.append(_make_issue("Accuracy", "MEDIUM", "AUD_SAMPLE_RATE", f"{sr}Hz", 1, f"Low audio sample rate ({sr} Hz).", "", "Resample/normalize cleanly.", auto_repairable=True))
    clipped = specs.get("clipped_samples", 0)
    if clipped > 10:
        issues.append(_make_issue("Validity", "HIGH", "AUD_CLIPPING", "amplitude", clipped, f"Detected {clipped} clipped sample(s).", "", "Normalize peak headroom.", auto_repairable=True))
    rms = specs.get("rms_level")
    if rms is not None and rms < 0.03:
        issues.append(_make_issue("Consistency", "MEDIUM", "AUD_LOW_LEVEL_OR_SILENCE", "rms", 1, f"Low audio volume (RMS={rms}).", "", "Normalize loudness & reduce background noise.", auto_repairable=True))
    sil = specs.get("silence_ratio")
    if sil is not None and sil > 0.65:
        issues.append(_make_issue("Completeness", "LOW", "AUD_LOW_LEVEL_OR_SILENCE", "silence", 1, f"High proportion of low-signal/silence frames ({round(sil*100,1)}%)."))

    dim_scores, overall = _compute_dimension_scores(issues, applicable)
    return {"issues": issues, "dimension_scores": dim_scores, "overall_score": overall, "rules_executed": rules, "shacl_conforms": None, "shacl_report": None}


def _assess_video(file_path: Path, fmt: str) -> dict[str, Any]:
    prof = profile_dataset_file(file_path, "VIDEO", fmt)
    specs = prof.get("media_specs") or {}
    issues: list[dict[str, Any]] = []
    applicable = {"Accuracy", "Consistency", "Validity"}
    rules = ["VID_RESOLUTION", "VID_FRAME_RATE", "VID_SAMPLE_SHARPNESS_BRIGHTNESS"]

    h = specs.get("height", 0)
    fps = specs.get("fps", 0)
    if h and h < 720:
        issues.append(_make_issue("Accuracy", "MEDIUM", "VID_RESOLUTION", f"{specs.get('resolution')}", 1, f"Sub-HD video resolution ({specs.get('resolution')}).", "", "Upscale with aspect-ratio preservation if hardware permits.", auto_repairable=True))
    if fps and fps < 24:
        issues.append(_make_issue("Consistency", "MEDIUM", "VID_FRAME_RATE", f"{fps}fps", 1, f"Low frame rate ({fps} fps).", "", "Interpolate frames cleanly to 30 fps if suitable.", auto_repairable=True))
    if specs.get("sample_frame_sharpness", 100) < 50:
        issues.append(_make_issue("Accuracy", "MEDIUM", "VID_SAMPLE_SHARPNESS_BRIGHTNESS", "sharpness", 1, "Video frames exhibit softness/blur.", "", "Apply spatial denoising & subtle sharpening.", auto_repairable=True))

    dim_scores, overall = _compute_dimension_scores(issues, applicable)
    return {"issues": issues, "dimension_scores": dim_scores, "overall_score": overall, "rules_executed": rules, "shacl_conforms": None, "shacl_report": None}


def run_quality_assessment(
    file_path: Path,
    category: str,
    fmt: str,
    custom_shacl: str | None = None,
) -> dict[str, Any]:
    if category == "STRUCTURED" and fmt != "jsonld":
        return _assess_structured(file_path, fmt)
    if category == "SEMANTIC" or fmt == "jsonld":
        return _assess_semantic(file_path, fmt, custom_shacl=custom_shacl)
    if category == "DOCUMENT":
        return _assess_document(file_path, fmt)
    if category == "IMAGE":
        return _assess_image(file_path, fmt)
    if category == "AUDIO":
        return _assess_audio(file_path, fmt)
    if category == "VIDEO":
        return _assess_video(file_path, fmt)
    raise ValueError(f"Unsupported category: {category}")


def persist_quality_assessment(
    dataset_id: str,
    owner_id: str,
    result: dict[str, Any],
    *,
    phase: str = "BEFORE_REPAIR",
    job_id: str | None = None,
) -> dict[str, Any]:
    assessment_id = str(uuid.uuid4())
    now = utc_now()
    issues = result["issues"]
    counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for iss in issues:
        counts[iss["severity"]] = counts.get(iss["severity"], 0) + 1

    summary = (
        f"Deterministic assessment ({phase}) scored {result['overall_score']}/100 across "
        f"{len([v for v in result['dimension_scores'].values() if v is not None])} applicable quality dimensions "
        f"with {len(issues)} issue(s) detected."
    )

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO quality_assessments (
                id, dataset_id, job_id, owner_id, phase, overall_score, dimension_scores,
                total_issues, critical_issues, high_issues, medium_issues, low_issues,
                rules_executed, summary, shacl_conforms, shacl_report, assessed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assessment_id,
                dataset_id,
                job_id,
                owner_id,
                phase,
                result["overall_score"],
                json.dumps(result["dimension_scores"]),
                len(issues),
                counts["CRITICAL"],
                counts["HIGH"],
                counts["MEDIUM"],
                counts["LOW"],
                json.dumps(result["rules_executed"]),
                summary,
                None if result["shacl_conforms"] is None else (1 if result["shacl_conforms"] else 0),
                result["shacl_report"],
                now,
            ),
        )
        for iss in issues:
            conn.execute(
                """
                INSERT INTO quality_issues (
                    id, assessment_id, dataset_id, owner_id, dimension, severity, rule_id,
                    affected_location, affected_count, issue_description, sample_value,
                    suggested_action, auto_repairable, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
                """,
                (
                    str(uuid.uuid4()),
                    assessment_id,
                    dataset_id,
                    owner_id,
                    iss["dimension"],
                    iss["severity"],
                    iss["rule_id"],
                    iss["affected_location"],
                    iss["affected_count"],
                    iss["issue_description"],
                    iss["sample_value"],
                    iss["suggested_action"],
                    1 if iss["auto_repairable"] else 0,
                    now,
                ),
            )
        if phase == "BEFORE_REPAIR":
            conn.execute("UPDATE datasets SET status = 'ASSESSED', updated_at = ? WHERE id = ?", (now, dataset_id))

        saved = row_to_dict(conn.execute("SELECT * FROM quality_assessments WHERE id = ?", (assessment_id,)).fetchone())
        saved_issues = [
            dict(r) for r in conn.execute("SELECT * FROM quality_issues WHERE assessment_id = ?", (assessment_id,)).fetchall()
        ]

    if saved:
        saved["dimension_scores"] = json.loads(saved["dimension_scores"])
        saved["rules_executed"] = json.loads(saved["rules_executed"])
    return {"assessment": saved, "issues": saved_issues}
