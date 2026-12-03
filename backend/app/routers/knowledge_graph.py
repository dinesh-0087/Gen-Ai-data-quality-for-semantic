from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..celery_app import create_job_record, update_job_status
from ..db import db_session, row_to_dict
from ..security import enforce_dataset_ownership, get_current_user, require_roles, write_audit_log
from ..services.knowledge_graph import build_knowledge_graph_for_dataset, get_knowledge_graph_by_dataset
from ..storage import resolve_private_path

router = APIRouter(prefix="/api/knowledge-graph", tags=["Interactive Knowledge Graph"])


@router.post("/{dataset_id}/build")
def build_graph(
    dataset_id: str,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    file_path = resolve_private_path(ds["storage_bucket"], ds["storage_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Dataset file missing.")

    job = create_job_record(dataset_id, user["id"], "KNOWLEDGE_GRAPH")
    update_job_status(job["id"], status="Analysing", progress_percent=30, current_step="Extracting entities & RDF triples", started=True)
    try:
        kg_bundle = build_knowledge_graph_for_dataset(ds, file_path)
        update_job_status(
            job["id"],
            status="Completed",
            progress_percent=100,
            current_step="Knowledge graph constructed",
            result_summary=kg_bundle["graph"]["quality_report"],
            completed=True,
        )
        write_audit_log(user["id"], user["email"], "BUILD_KNOWLEDGE_GRAPH", "dataset", dataset_id, {}, request)
        return kg_bundle
    except Exception as exc:
        update_job_status(job["id"], status="Failed", progress_percent=100, error_message=str(exc), completed=True)
        raise HTTPException(status_code=400, detail=f"Knowledge graph construction failed: {exc}")


@router.get("/{dataset_id}")
def get_graph(dataset_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    kg = get_knowledge_graph_by_dataset(dataset_id)
    if not kg:
        return {"graph": None, "entities": [], "relationships": []}
    return kg


@router.get("/{dataset_id}/turtle")
def download_turtle(dataset_id: str, user: dict = Depends(get_current_user)):
    with db_session() as conn:
        ds = enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    kg = get_knowledge_graph_by_dataset(dataset_id)
    if not kg or not kg["graph"].get("rdf_turtle"):
        raise HTTPException(status_code=404, detail="Knowledge graph has not been built for this dataset.")
    filename = f"{ds['safe_filename'].rsplit('.', 1)[0]}_knowledge_graph.ttl"
    return Response(
        content=kg["graph"]["rdf_turtle"],
        media_type="text/turtle",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
