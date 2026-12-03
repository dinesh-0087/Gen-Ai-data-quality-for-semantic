from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from ..celery_app import create_job_record, update_job_status
from ..db import db_session, row_to_dict
from ..security import enforce_dataset_ownership, get_current_user, require_roles, write_audit_log
from ..services.repair_text_data import run_text_or_data_repair
from ..storage import create_signed_download_token, resolve_private_path, verify_signed_download_token

router = APIRouter(prefix="/api/repairs", tags=["Automatic Repair & Cleaning"])


@router.post("/{dataset_id}/run")
def run_repair(
    dataset_id: str,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )

    if ds["file_category"] not in ("DOCUMENT", "STRUCTURED", "SEMANTIC"):
        raise HTTPException(
            status_code=400,
            detail="Use the dedicated Image, Audio, or Video Enhancement endpoints for multimedia files.",
        )

    job = create_job_record(dataset_id, user["id"], "REPAIR")
    update_job_status(job["id"], status="Repairing", progress_percent=40, current_step="Executing deterministic & SHACL repairs", started=True)
    try:
        res = run_text_or_data_repair(dataset_id, ds["owner_id"], job_id=job["id"])
        update_job_status(
            job["id"],
            status="Completed",
            progress_percent=100,
            current_step="Repair & verification completed",
            result_summary={
                "original_score": res["repair_result"]["original_score"],
                "final_score": res["repair_result"]["final_score"],
                "verification_status": res["repair_result"]["verification_status"],
            },
            completed=True,
        )
        write_audit_log(
            user["id"],
            user["email"],
            "AUTO_REPAIR",
            "dataset",
            dataset_id,
            {"result_id": res["repair_result"]["id"], "final_score": res["repair_result"]["final_score"]},
            request,
        )
        return res
    except Exception as exc:
        update_job_status(job["id"], status="Failed", progress_percent=100, error_message=str(exc), completed=True)
        raise HTTPException(status_code=400, detail=f"Repair failed: {exc}")


@router.get("/{dataset_id}")
def get_repairs(dataset_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
        results = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM repair_results WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,)
            ).fetchall()
        ]
        ops = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM repair_operations WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,)
            ).fetchall()
        ]
    for res in results:
        try:
            res["verification_details"] = json.loads(res.get("verification_details") or "{}")
        except Exception:
            res["verification_details"] = {}
    return {"repair_results": results, "operations": ops}


@router.get("/results/{result_id}/signed-url")
def get_repair_signed_url(result_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        res = row_to_dict(conn.execute("SELECT * FROM repair_results WHERE id = ?", (result_id,)).fetchone())
    if not res:
        raise HTTPException(status_code=404, detail="Repair output not found.")
    if user["role"] != "ADMIN" and res["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied.")
    token = create_signed_download_token(res["storage_bucket"], res["storage_path"], res["owner_id"], expires_in_seconds=900)
    return {"download_url": f"/api/repairs/results/{result_id}/download?token={token}"}


@router.get("/results/{result_id}/download")
def download_repair_output(result_id: str, token: str = Query(...)):
    with db_session() as conn:
        res = row_to_dict(conn.execute("SELECT * FROM repair_results WHERE id = ?", (result_id,)).fetchone())
    if not res:
        raise HTTPException(status_code=404, detail="Repair output not found.")
    if not verify_signed_download_token(res["storage_bucket"], res["storage_path"], res["owner_id"], token):
        raise HTTPException(status_code=403, detail="Invalid or expired signed download URL.")
    file_path = resolve_private_path(res["storage_bucket"], res["storage_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Processed file missing from private storage.")
    return FileResponse(path=file_path, filename=res["output_filename"])
