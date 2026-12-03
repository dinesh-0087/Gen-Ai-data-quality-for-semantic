from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException

from ..db import db_session, row_to_dict, utc_now
from ..security import get_current_user

router = APIRouter(prefix="/api/jobs", tags=["Processing History & Jobs"])


@router.get("")
def list_jobs(status: str | None = None, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        q = """
            SELECT j.*, d.original_filename, d.file_category, d.file_format
            FROM processing_jobs j
            JOIN datasets d ON d.id = j.dataset_id
        """
        params: list[str] = []
        clauses: list[str] = []
        if user["role"] != "ADMIN":
            clauses.append("j.owner_id = ?")
            params.append(user["id"])
        if status and status != "ALL":
            clauses.append("j.status = ?")
            params.append(status)
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY j.created_at DESC LIMIT 200"
        rows = conn.execute(q, tuple(params)).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        try:
            d["result_summary"] = json.loads(d.get("result_summary") or "{}")
        except Exception:
            d["result_summary"] = {}
        items.append(d)
    return {"jobs": items}


@router.get("/{job_id}")
def get_job(job_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        row = row_to_dict(conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone())
    if not row:
        raise HTTPException(status_code=404, detail="Job not found.")
    if user["role"] != "ADMIN" and row["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied.")
    try:
        row["result_summary"] = json.loads(row.get("result_summary") or "{}")
    except Exception:
        row["result_summary"] = {}
    return {"job": row}


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        row = row_to_dict(conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone())
        if not row:
            raise HTTPException(status_code=404, detail="Job not found.")
        if user["role"] != "ADMIN" and row["owner_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Access denied.")
        if row["status"] in ("Completed", "Failed", "Cancelled"):
            return {"job": row, "message": f"Job already {row['status']}."}
        conn.execute(
            "UPDATE processing_jobs SET status = 'Cancelled', current_step = 'Cancelled by user', updated_at = ? WHERE id = ?",
            (utc_now(), job_id),
        )
        updated = row_to_dict(conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone())
    return {"job": updated}
