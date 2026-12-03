from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ..db import db_session, row_to_dict
from ..security import enforce_dataset_ownership, get_current_user, require_roles, write_audit_log
from ..services.ai_engine import (
    check_ai_availability,
    get_ai_config,
    run_deterministic_diagnostics,
    run_open_source_ai_task,
    update_ai_config,
)

router = APIRouter(prefix="/api/ai", tags=["Open-Source Generative AI Engine"])


class AIConfigUpdate(BaseModel):
    provider: str | None = None
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    huggingface_model: str | None = None
    hf_token: str | None = None
    spacy_model: str | None = None


class AIAnalyzeRequest(BaseModel):
    task_type: str = "EXPLAIN_ISSUES"
    question: str | None = None


@router.get("/status")
def ai_status(_user: dict = Depends(get_current_user)):
    return check_ai_availability()


@router.get("/config")
def read_ai_config(_user: dict = Depends(get_current_user)):
    return {"config": get_ai_config()}


@router.put("/config")
def save_ai_config(
    body: AIConfigUpdate,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    updated = update_ai_config(body.model_dump(), user["id"])
    safe_audit = {k: v for k, v in updated.items() if "token" not in k.lower()}
    write_audit_log(user["id"], user["email"], "UPDATE_AI_CONFIG", "system_settings", "ai_config", safe_audit, request)
    return {"config": updated}


@router.post("/{dataset_id}/deterministic-diagnostics")
def deterministic_diagnostics(
    dataset_id: str,
    body: AIAnalyzeRequest,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    run = run_deterministic_diagnostics(dataset_id, user["id"], body.task_type, body.question)
    write_audit_log(
        user["id"],
        user["email"],
        "DETERMINISTIC_DIAGNOSTICS",
        "dataset",
        dataset_id,
        {"task_type": body.task_type},
        request,
    )
    return {"run": run}


@router.post("/{dataset_id}/analyze")
def analyze_dataset_with_ai(
    dataset_id: str,
    body: AIAnalyzeRequest,
    request: Request,
    user: dict = Depends(require_roles({"ADMIN", "DATA_STEWARD", "ANALYST"})),
):
    with db_session() as conn:
        enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
    run = run_open_source_ai_task(dataset_id, user["id"], body.task_type, body.question)
    write_audit_log(
        user["id"],
        user["email"],
        "AI_MODEL_RUN",
        "dataset",
        dataset_id,
        {"task_type": body.task_type, "status": run["status"], "model": run["model_name"]},
        request,
    )
    return {"run": run}


@router.get("/{dataset_id}/runs")
def list_ai_runs(dataset_id: str, user: dict = Depends(get_current_user)):
    import json

    with db_session() as conn:
        enforce_dataset_ownership(
            row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()), user
        )
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM ai_model_runs WHERE dataset_id = ? ORDER BY created_at DESC LIMIT 50", (dataset_id,)
            ).fetchall()
        ]
    for r in rows:
        try:
            r["response_json"] = json.loads(r.get("response_json") or "{}")
        except Exception:
            r["response_json"] = {}
    return {"runs": rows}
