from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..celery_app import create_job_record, update_job_status
from ..db import db_session, row_to_dict, utc_now
from ..security import (
    enforce_dataset_ownership,
    get_current_user,
    require_roles,
    sanitize_filename,
    write_audit_log,
)
from ..services.profiler import profile_dataset_file
from ..services.semantic_mapper import convert_structured_to_rdf
from ..services.upload_validator import SUPPORTED_EXTENSIONS, validate_and_preview_upload
from ..storage import (
    create_signed_download_token,
    delete_private_file,
    resolve_private_path,
    save_private_bytes,
    verify_signed_download_token,
)

router = APIRouter(prefix="/api/datasets", tags=["Universal Upload & Data Profiling"])


class SemanticMapRequest(BaseModel):
    base_uri: str = "http://semanticdq.org/resource/"
    entity_class: str = "Entity"
    subject_column: str | None = None
    type_column: str | None = None
    predicate_map: dict[str, str] = {}
    relationship_mappings: list[dict[str, str]] = []


def _hydrate_dataset(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    try:
        out["preview"] = json.loads(out.pop("preview_json", "{}") or "{}")
    except Exception:
        out["preview"] = {}
    return out


def _hydrate_profile(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    out = dict(row)
    for k in ("profile_summary", "schema_info", "statistics", "media_specs", "semantic_stats"):
        try:
            out[k] = json.loads(out.get(k) or ("[]" if k == "schema_info" else "{}"))
        except Exception:
            out[k] = [] if k == "schema_info" else {}
    return out


@router.get("/supported-formats")
def get_supported_formats():
    grouped: dict[str, list[str]] = {}
    for ext, (cat, _mime) in SUPPORTED_EXTENSIONS.items():
        grouped.setdefault(cat, []).append(ext.upper())
    return {"formats": grouped}


@router.post("/upload", status_code=201)
async def upload_files(
    request: Request,
    files: list[UploadFile] = File(...),
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required.")

    uploaded_results: list[dict[str, Any]] = []
    rejected_files: list[dict[str, str]] = []

    for upload in files:
        raw_name = upload.filename or "unnamed"
        content = await upload.read()
        validation = validate_and_preview_upload(raw_name, content)

        if not validation.valid:
            rejected_files.append({"filename": raw_name, "error": validation.error or "Validation failed"})
            write_audit_log(
                user["id"],
                user["email"],
                "UPLOAD_REJECTED",
                "dataset",
                None,
                {"filename": raw_name, "reason": validation.error},
                request,
            )
            continue

        dataset_id = str(uuid.uuid4())
        safe_name = sanitize_filename(raw_name)
        storage_path, full_path, sha256 = save_private_bytes(
            "dq-originals", user["id"], f"{dataset_id}/{safe_name}", content
        )
        now = utc_now()

        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    id, owner_id, original_filename, safe_filename, file_category, file_format,
                    mime_type, file_size_bytes, sha256_hash, storage_bucket, storage_path,
                    status, preview_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'dq-originals', ?, 'UPLOADED', ?, ?, ?)
                """,
                (
                    dataset_id,
                    user["id"],
                    raw_name,
                    safe_name,
                    validation.category,
                    validation.format,
                    validation.mime_type,
                    len(content),
                    sha256,
                    storage_path,
                    json.dumps(validation.preview or {}),
                    now,
                    now,
                ),
            )

        # Profile immediately (Phase 1 deterministic profiler) and record job history
        job = create_job_record(dataset_id, user["id"], "PROFILE")
        update_job_status(job["id"], status="Analysing", progress_percent=40, current_step="Profiling uploaded file", started=True)
        try:
            profile = profile_dataset_file(full_path, validation.category, validation.format)
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO dataset_metadata (
                        id, dataset_id, owner_id, profile_summary, schema_info, statistics,
                        extracted_text, media_specs, semantic_stats, profiled_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        dataset_id,
                        user["id"],
                        json.dumps(profile["profile_summary"]),
                        json.dumps(profile["schema_info"]),
                        json.dumps(profile["statistics"]),
                        profile["extracted_text"],
                        json.dumps(profile["media_specs"]),
                        json.dumps(profile["semantic_stats"]),
                        utc_now(),
                    ),
                )
                conn.execute(
                    "UPDATE datasets SET status = 'PROFILED', updated_at = ? WHERE id = ?",
                    (utc_now(), dataset_id),
                )
            update_job_status(
                job["id"],
                status="Completed",
                progress_percent=100,
                current_step="Profiling complete",
                result_summary=profile["profile_summary"],
                completed=True,
            )
        except Exception as exc:
            update_job_status(
                job["id"],
                status="Failed",
                progress_percent=100,
                current_step="Profiling failed",
                error_message=str(exc),
                completed=True,
            )

        with db_session() as conn:
            ds_row = row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone())
            meta_row = row_to_dict(conn.execute("SELECT * FROM dataset_metadata WHERE dataset_id = ?", (dataset_id,)).fetchone())

        write_audit_log(
            user["id"],
            user["email"],
            "UPLOAD_DATASET",
            "dataset",
            dataset_id,
            {"filename": raw_name, "category": validation.category, "format": validation.format, "bytes": len(content)},
            request,
        )

        uploaded_results.append({
            "dataset": _hydrate_dataset(ds_row),  # type: ignore[arg-type]
            "profile": _hydrate_profile(meta_row),
            "warnings": validation.warnings or [],
            "job_id": job["id"],
        })

    if not uploaded_results and rejected_files:
        raise HTTPException(status_code=400, detail={"message": "All uploaded files failed validation.", "rejected": rejected_files})

    return {"uploaded": uploaded_results, "rejected": rejected_files}


@router.get("")
def list_datasets(
    category: str | None = None,
    user: dict = Depends(get_current_user),
):
    with db_session() as conn:
        query = """
            SELECT d.*, dm.profile_summary, dm.profiled_at,
                   (SELECT qa.overall_score FROM quality_assessments qa WHERE qa.dataset_id = d.id ORDER BY qa.assessed_at DESC LIMIT 1) as latest_score
            FROM datasets d
            LEFT JOIN dataset_metadata dm ON dm.dataset_id = d.id
        """
        params: list[Any] = []
        clauses: list[str] = []
        if user["role"] != "ADMIN":
            clauses.append("d.owner_id = ?")
            params.append(user["id"])
        if category and category != "ALL":
            clauses.append("d.file_category = ?")
            params.append(category.upper())
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY d.created_at DESC"
        rows = conn.execute(query, tuple(params)).fetchall()

    datasets = []
    for r in rows:
        item = _hydrate_dataset(dict(r))
        try:
            item["profile_summary"] = json.loads(item.get("profile_summary") or "{}")
        except Exception:
            item["profile_summary"] = {}
        datasets.append(item)
    return {"datasets": datasets}


@router.get("/{dataset_id}")
def get_dataset_detail(dataset_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        ds = row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone())
        ds = enforce_dataset_ownership(ds, user)
        meta = row_to_dict(conn.execute("SELECT * FROM dataset_metadata WHERE dataset_id = ?", (dataset_id,)).fetchone())
        assessments = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM quality_assessments WHERE dataset_id = ? ORDER BY assessed_at DESC", (dataset_id,)
            ).fetchall()
        ]
        repairs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM repair_results WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,)
            ).fetchall()
        ]
    return {
        "dataset": _hydrate_dataset(ds),
        "profile": _hydrate_profile(meta),
        "assessments": assessments,
        "repair_results": repairs,
    }


@router.post("/{dataset_id}/profile")
def rerun_profile(dataset_id: str, user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"}))):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    file_path = resolve_private_path(ds["storage_bucket"], ds["storage_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Original dataset file missing from private storage.")
    try:
        profile = profile_dataset_file(file_path, ds["file_category"], ds["file_format"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Profiling failed: {exc}")
    with db_session() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO dataset_metadata (
                id, dataset_id, owner_id, profile_summary, schema_info, statistics,
                extracted_text, media_specs, semantic_stats, profiled_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                dataset_id,
                ds["owner_id"],
                json.dumps(profile["profile_summary"]),
                json.dumps(profile["schema_info"]),
                json.dumps(profile["statistics"]),
                profile["extracted_text"],
                json.dumps(profile["media_specs"]),
                json.dumps(profile["semantic_stats"]),
                utc_now(),
            ),
        )
        conn.execute("UPDATE datasets SET status = 'PROFILED', updated_at = ? WHERE id = ?", (utc_now(), dataset_id))
        meta = row_to_dict(conn.execute("SELECT * FROM dataset_metadata WHERE dataset_id = ?", (dataset_id,)).fetchone())
    return {"profile": _hydrate_profile(meta)}


@router.post("/{dataset_id}/convert-semantic", status_code=201)
def convert_dataset_to_semantic_rdf(
    dataset_id: str,
    body: SemanticMapRequest,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    if ds["file_category"] != "STRUCTURED":
        raise HTTPException(status_code=400, detail="Semantic mapping conversion applies to structured datasets (CSV/Excel/JSON).")

    source_path = resolve_private_path(ds["storage_bucket"], ds["storage_path"])
    turtle_text, triple_count, summary = convert_structured_to_rdf(
        source_path,
        ds["file_format"],
        base_uri=body.base_uri,
        entity_class=body.entity_class,
        subject_column=body.subject_column,
        predicate_map=body.predicate_map,
        type_column=body.type_column,
        relationship_mappings=body.relationship_mappings,
    )

    new_id = str(uuid.uuid4())
    base_stem = sanitize_filename(ds["safe_filename"].rsplit(".", 1)[0])
    new_filename = f"{base_stem}_mapped.ttl"
    content_bytes = turtle_text.encode("utf-8")
    storage_path, full_path, sha256 = save_private_bytes("dq-originals", user["id"], f"{new_id}/{new_filename}", content_bytes)
    now = utc_now()

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO datasets (
                id, owner_id, original_filename, safe_filename, file_category, file_format,
                mime_type, file_size_bytes, sha256_hash, storage_bucket, storage_path,
                status, preview_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'SEMANTIC', 'ttl', 'text/turtle', ?, ?, 'dq-originals', ?, 'PROFILED', ?, ?, ?)
            """,
            (
                new_id,
                user["id"],
                new_filename,
                new_filename,
                len(content_bytes),
                sha256,
                storage_path,
                json.dumps({"triples": triple_count, "converted_from_dataset_id": dataset_id, **summary}),
                now,
                now,
            ),
        )
        profile = profile_dataset_file(full_path, "SEMANTIC", "ttl")
        conn.execute(
            """
            INSERT INTO dataset_metadata (
                id, dataset_id, owner_id, profile_summary, schema_info, statistics,
                extracted_text, media_specs, semantic_stats, profiled_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                new_id,
                user["id"],
                json.dumps(profile["profile_summary"]),
                json.dumps(profile["schema_info"]),
                json.dumps(profile["statistics"]),
                None,
                "{}",
                json.dumps(profile["semantic_stats"]),
                now,
            ),
        )
        new_ds = row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (new_id,)).fetchone())

    write_audit_log(
        user["id"],
        user["email"],
        "SEMANTIC_MAPPING_CONVERSION",
        "dataset",
        new_id,
        {"source_dataset_id": dataset_id, "triples": triple_count},
        request,
    )
    return {"semantic_dataset": _hydrate_dataset(new_ds), "summary": summary}  # type: ignore[arg-type]


@router.get("/{dataset_id}/signed-url")
def get_original_signed_url(dataset_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    token = create_signed_download_token(ds["storage_bucket"], ds["storage_path"], ds["owner_id"], expires_in_seconds=900)
    return {"download_url": f"/api/datasets/{dataset_id}/download?token={token}", "expires_in_seconds": 900}


@router.get("/{dataset_id}/download")
def download_original_dataset(
    dataset_id: str,
    token: str = Query(...),
):
    with db_session() as conn:
        ds = row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone())
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if not verify_signed_download_token(ds["storage_bucket"], ds["storage_path"], ds["owner_id"], token):
        raise HTTPException(status_code=403, detail="Invalid or expired signed download URL.")
    file_path = resolve_private_path(ds["storage_bucket"], ds["storage_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found in storage.")
    return FileResponse(path=file_path, filename=ds["original_filename"], media_type=ds["mime_type"])


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: str,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
        repairs = conn.execute("SELECT storage_bucket, storage_path FROM repair_results WHERE dataset_id = ?", (dataset_id,)).fetchall()
        reports = conn.execute("SELECT storage_bucket, storage_path FROM generated_reports WHERE dataset_id = ?", (dataset_id,)).fetchall()
        conn.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))

    delete_private_file(ds["storage_bucket"], ds["storage_path"])
    for r in repairs:
        delete_private_file(r["storage_bucket"], r["storage_path"])
    for rep in reports:
        delete_private_file(rep["storage_bucket"], rep["storage_path"])

    write_audit_log(user["id"], user["email"], "DELETE_DATASET", "dataset", dataset_id, {"filename": ds["original_filename"]}, request)
    return {"message": "Dataset and associated artifacts deleted."}
