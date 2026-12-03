from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..db import db_session, row_to_dict
from ..security import enforce_dataset_ownership, get_current_user, require_roles, write_audit_log
from ..services.report_generator import generate_dataset_report
from ..storage import create_signed_download_token, resolve_private_path, verify_signed_download_token

router = APIRouter(prefix="/api/reports", tags=["Reports & Exports"])


class GenerateReportRequest(BaseModel):
    format: str = "PDF"  # PDF | CSV | XLSX | JSON | RDF_TTL


@router.post("/{dataset_id}/generate", status_code=201)
def create_report(
    dataset_id: str,
    body: GenerateReportRequest,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    try:
        saved = generate_dataset_report(dataset_id, ds["owner_id"], body.format)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    write_audit_log(user["id"], user["email"], "GENERATE_REPORT", "dataset", dataset_id, {"format": body.format, "report_id": saved["id"]}, request)
    return {"report": saved}


@router.get("")
def list_reports(user: dict = Depends(get_current_user)):
    with db_session() as conn:
        if user["role"] == "ADMIN":
            rows = conn.execute(
                """
                SELECT r.*, d.original_filename, d.file_category
                FROM generated_reports r
                JOIN datasets d ON d.id = r.dataset_id
                ORDER BY r.created_at DESC
                """
            ).fetchall()
            artifacts = conn.execute(
                """
                SELECT rr.*, d.original_filename, d.file_category
                FROM repair_results rr
                JOIN datasets d ON d.id = rr.dataset_id
                ORDER BY rr.created_at DESC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT r.*, d.original_filename, d.file_category
                FROM generated_reports r
                JOIN datasets d ON d.id = r.dataset_id
                WHERE r.owner_id = ?
                ORDER BY r.created_at DESC
                """,
                (user["id"],),
            ).fetchall()
            artifacts = conn.execute(
                """
                SELECT rr.*, d.original_filename, d.file_category
                FROM repair_results rr
                JOIN datasets d ON d.id = rr.dataset_id
                WHERE rr.owner_id = ?
                ORDER BY rr.created_at DESC
                """,
                (user["id"],),
            ).fetchall()

    rep_list = []
    for r in rows:
        d = dict(r)
        d["summary_json"] = json.loads(d.get("summary_json") or "{}")
        rep_list.append(d)
    return {"reports": rep_list, "processed_artifacts": [dict(a) for a in artifacts]}


@router.get("/{report_id}/signed-url")
def get_report_signed_url(report_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        rep = row_to_dict(conn.execute("SELECT * FROM generated_reports WHERE id = ?", (report_id,)).fetchone())
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    if user["role"] != "ADMIN" and rep["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied.")
    token = create_signed_download_token(rep["storage_bucket"], rep["storage_path"], rep["owner_id"], expires_in_seconds=900)
    return {"download_url": f"/api/reports/{report_id}/download?token={token}"}


@router.get("/{report_id}/download")
def download_report(report_id: str, token: str = Query(...)):
    with db_session() as conn:
        rep = row_to_dict(conn.execute("SELECT * FROM generated_reports WHERE id = ?", (report_id,)).fetchone())
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not verify_signed_download_token(rep["storage_bucket"], rep["storage_path"], rep["owner_id"], token):
        raise HTTPException(status_code=403, detail="Invalid or expired signed download URL.")
    file_path = resolve_private_path(rep["storage_bucket"], rep["storage_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Report file missing.")
    return FileResponse(path=file_path, filename=rep["filename"])
