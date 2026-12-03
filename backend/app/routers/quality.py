from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..celery_app import create_job_record, update_job_status
from ..db import db_session, row_to_dict
from ..security import enforce_dataset_ownership, get_current_user, require_roles, write_audit_log
from ..services.quality_engine import persist_quality_assessment, run_quality_assessment
from ..storage import resolve_private_path

router = APIRouter(prefix="/api/quality", tags=["Quality Assessment Engine"])


class AssessRequest(BaseModel):
    custom_shacl: str | None = None


@router.post("/{dataset_id}/assess")
def assess_dataset(
    dataset_id: str,
    request: Request,
    body: AssessRequest = AssessRequest(),
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    file_path = resolve_private_path(ds["storage_bucket"], ds["storage_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Original dataset file missing from storage.")

    job = create_job_record(dataset_id, user["id"], "ASSESS")
    update_job_status(job["id"], status="Assessing", progress_percent=35, current_step="Running deterministic & SHACL rules", started=True)
    try:
        res = run_quality_assessment(file_path, ds["file_category"], ds["file_format"], custom_shacl=body.custom_shacl)
        saved = persist_quality_assessment(dataset_id, ds["owner_id"], res, phase="BEFORE_REPAIR", job_id=job["id"])
        update_job_status(
            job["id"],
            status="Completed",
            progress_percent=100,
            current_step="Quality assessment completed",
            result_summary={"overall_score": res["overall_score"], "issues": len(res["issues"])},
            completed=True,
        )
        write_audit_log(
            user["id"],
            user["email"],
            "QUALITY_ASSESSMENT",
            "dataset",
            dataset_id,
            {"overall_score": res["overall_score"], "issues": len(res["issues"])},
            request,
        )
        return saved
    except Exception as exc:
        update_job_status(job["id"], status="Failed", progress_percent=100, error_message=str(exc), completed=True)
        raise HTTPException(status_code=400, detail=f"Quality assessment failed: {exc}")


@router.get("/{dataset_id}")
def get_assessments(dataset_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
        assessments = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM quality_assessments WHERE dataset_id = ? ORDER BY assessed_at DESC", (dataset_id,)
            ).fetchall()
        ]
        issues = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM quality_issues WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,)
            ).fetchall()
        ]
    for a in assessments:
        a["dimension_scores"] = json.loads(a.get("dimension_scores") or "{}")
        a["rules_executed"] = json.loads(a.get("rules_executed") or "[]")
    return {"assessments": assessments, "issues": issues}
