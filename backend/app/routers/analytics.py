from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends

from ..db import db_session
from ..security import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["Quality Analytics"])


@router.get("/summary")
def get_analytics_summary(user: dict = Depends(get_current_user)):
    is_admin = user["role"] == "ADMIN"
    owner_filter = "" if is_admin else " WHERE owner_id = ?"
    params: tuple[Any, ...] = () if is_admin else (user["id"],)

    with db_session() as conn:
        datasets = [dict(r) for r in conn.execute(f"SELECT * FROM datasets{owner_filter}", params).fetchall()]
        metas = [dict(r) for r in conn.execute(f"SELECT * FROM dataset_metadata{owner_filter}", params).fetchall()]
        assessments = [
            dict(r)
            for r in conn.execute(f"SELECT * FROM quality_assessments{owner_filter} ORDER BY assessed_at ASC", params).fetchall()
        ]
        issues = [dict(r) for r in conn.execute(f"SELECT * FROM quality_issues{owner_filter}", params).fetchall()]
        repairs = [
            dict(r)
            for r in conn.execute(f"SELECT * FROM repair_results{owner_filter} ORDER BY created_at DESC", params).fetchall()
        ]
        jobs = [
            dict(r)
            for r in conn.execute(f"SELECT * FROM processing_jobs{owner_filter} ORDER BY created_at ASC", params).fetchall()
        ]

    # Total records & triples from profiled metadata
    total_records = 0
    total_triples = 0
    for m in metas:
        ps = json.loads(m.get("profile_summary") or "{}")
        total_records += int(ps.get("total_records") or 0)
        total_triples += int(ps.get("total_triples") or 0)

    # Latest assessment per dataset
    latest_by_ds: dict[str, dict[str, Any]] = {}
    before_by_ds: dict[str, dict[str, Any]] = {}
    after_by_ds: dict[str, dict[str, Any]] = {}
    for a in assessments:
        latest_by_ds[a["dataset_id"]] = a
        if a["phase"] == "BEFORE_REPAIR" and a["dataset_id"] not in before_by_ds:
            before_by_ds[a["dataset_id"]] = a
        if a["phase"] == "AFTER_REPAIR":
            after_by_ds[a["dataset_id"]] = a

    overall_scores = [float(a["overall_score"]) for a in latest_by_ds.values()]
    overall_quality_score = round(sum(overall_scores) / len(overall_scores), 2) if overall_scores else 0.0

    # Severity distribution from latest assessments
    latest_assessment_ids = {a["id"] for a in latest_by_ds.values()}
    sev_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for iss in issues:
        if iss["assessment_id"] in latest_assessment_ids:
            sev_counts[iss["severity"]] = sev_counts.get(iss["severity"], 0) + 1

    # Dimension averages
    dim_totals: dict[str, list[float]] = defaultdict(list)
    for a in latest_by_ds.values():
        ds_scores = json.loads(a.get("dimension_scores") or "{}")
        for dim, val in ds_scores.items():
            if val is not None:
                dim_totals[dim].append(float(val))
    quality_by_dimension = [
        {"dimension": dim, "average_score": round(sum(vals) / len(vals), 2)}
        for dim, vals in dim_totals.items()
    ]

    # Issues resolved
    issues_resolved = sum(int(r.get("issues_repaired") or 0) for r in repairs)

    # Job stats
    completed_jobs = [j for j in jobs if j["status"] == "Completed"]
    failed_jobs = [j for j in jobs if j["status"] == "Failed"]
    awaiting_jobs = [
        j for j in jobs if j["status"] in ("Queued", "Uploading", "Analysing", "Assessing", "Repairing", "Verifying")
    ]
    durations = [int(j["duration_ms"]) for j in completed_jobs if j.get("duration_ms") is not None]
    avg_processing_ms = round(sum(durations) / len(durations), 1) if durations else 0.0

    ds_name_map = {d["id"]: d["original_filename"] for d in datasets}
    ds_cat_map = {d["id"]: d["file_category"] for d in datasets}

    # Dataset comparison & before-vs-after
    dataset_comparison = [
        {
            "dataset_id": ds_id,
            "filename": ds_name_map.get(ds_id, ds_id[:8]),
            "category": ds_cat_map.get(ds_id, "UNKNOWN"),
            "score": float(a["overall_score"]),
            "issues": int(a["total_issues"]),
        }
        for ds_id, a in latest_by_ds.items()
    ]

    before_after = [
        {
            "filename": ds_name_map.get(ds_id, ds_id[:8]),
            "before_score": float(before_by_ds[ds_id]["overall_score"]) if ds_id in before_by_ds else float(r.get("original_score") or 0),
            "after_score": float(r.get("final_score") or 0),
            "repaired": int(r.get("issues_repaired") or 0),
        }
        for ds_id, r in {r["dataset_id"]: r for r in repairs}.items()
    ]

    media_results = [
        {
            "filename": ds_name_map.get(r["dataset_id"], r["output_filename"]),
            "output_filename": r["output_filename"],
            "category": ds_cat_map.get(r["dataset_id"], ""),
            "original_score": r["original_score"],
            "final_score": r["final_score"],
            "verification_status": r["verification_status"],
            "processing_time_ms": r["processing_time_ms"],
        }
        for r in repairs
        if ds_cat_map.get(r["dataset_id"]) in ("IMAGE", "AUDIO", "VIDEO")
    ]

    processing_history_series = []
    by_day: dict[str, dict[str, int]] = defaultdict(lambda: {"completed": 0, "failed": 0})
    for j in jobs:
        day = (j.get("created_at") or "")[:10]
        if j["status"] == "Completed":
            by_day[day]["completed"] += 1
        elif j["status"] == "Failed":
            by_day[day]["failed"] += 1
    for day, cnts in sorted(by_day.items()):
        processing_history_series.append({"date": day, **cnts})

    return {
        "kpis": {
            "total_uploaded_files": len(datasets),
            "total_datasets_analysed": len(latest_by_ds),
            "total_records": total_records,
            "total_triples": total_triples,
            "overall_quality_score": overall_quality_score,
            "critical_issues": sev_counts["CRITICAL"],
            "high_priority_issues": sev_counts["HIGH"],
            "issues_resolved": issues_resolved,
            "files_processed_successfully": len(completed_jobs),
            "files_awaiting_processing": len(awaiting_jobs),
            "processing_failures": len(failed_jobs),
            "avg_processing_ms": avg_processing_ms,
        },
        "charts": {
            "quality_by_dimension": quality_by_dimension,
            "issue_severity_distribution": [
                {"severity": k, "count": v} for k, v in sev_counts.items()
            ],
            "dataset_comparison": dataset_comparison,
            "before_and_after": before_after,
            "processing_history": processing_history_series,
            "media_enhancement_results": media_results,
        },
    }
