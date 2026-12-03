from __future__ import annotations

import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from celery import Celery

from .config import settings
from .db import db_session, row_to_dict, utc_now

celery_app = Celery(
    "dq_platform_workers",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=300,
    task_time_limit=360,
)

# Local thread-pool fallback when Redis/Celery worker is not running
_LOCAL_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="dq-worker")


def is_redis_available() -> bool:
    try:
        import redis

        r = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.4, socket_timeout=0.4)
        return bool(r.ping())
    except Exception:
        return False


def create_job_record(
    dataset_id: str,
    owner_id: str,
    job_type: str,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    with db_session() as conn:
        if idempotency_key:
            existing = row_to_dict(
                conn.execute(
                    "SELECT * FROM processing_jobs WHERE idempotency_key = ? AND owner_id = ?",
                    (idempotency_key, owner_id),
                ).fetchone()
            )
            if existing:
                return existing
        job_id = str(uuid.uuid4())
        now = utc_now()
        conn.execute(
            """
            INSERT INTO processing_jobs (
                id, dataset_id, owner_id, job_type, status, progress_percent,
                current_step, idempotency_key, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'Queued', 0, 'Waiting in queue', ?, ?, ?)
            """,
            (job_id, dataset_id, owner_id, job_type, idempotency_key, now, now),
        )
        return row_to_dict(conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone())  # type: ignore[return-value]


def update_job_status(
    job_id: str,
    *,
    status: str | None = None,
    progress_percent: int | None = None,
    current_step: str | None = None,
    error_message: str | None = None,
    result_summary: dict[str, Any] | None = None,
    started: bool = False,
    completed: bool = False,
    duration_ms: int | None = None,
) -> None:
    now = utc_now()
    with db_session() as conn:
        fields = ["updated_at = ?"]
        values: list[Any] = [now]
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if progress_percent is not None:
            fields.append("progress_percent = ?")
            values.append(max(0, min(100, progress_percent)))
        if current_step is not None:
            fields.append("current_step = ?")
            values.append(current_step)
        if error_message is not None:
            fields.append("error_message = ?")
            values.append(error_message)
        if result_summary is not None:
            fields.append("result_summary = ?")
            values.append(json.dumps(result_summary))
        if started:
            fields.append("started_at = ?")
            values.append(now)
        if completed:
            fields.append("completed_at = ?")
            values.append(now)
        if duration_ms is not None:
            fields.append("duration_ms = ?")
            values.append(duration_ms)
        values.append(job_id)
        conn.execute(f"UPDATE processing_jobs SET {', '.join(fields)} WHERE id = ?", tuple(values))


def dispatch_background_job(job_id: str, fn: Callable[..., dict[str, Any]], *args: Any, **kwargs: Any) -> None:
    """Runs job asynchronously in worker pool with retry & failure recovery."""
    def _runner() -> None:
        t0 = time.perf_counter()
        update_job_status(job_id, status="Analysing", progress_percent=15, current_step="Starting task", started=True)
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                # Check cancellation before starting
                with db_session() as conn:
                    row = conn.execute("SELECT status FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
                    if row and row["status"] == "Cancelled":
                        return
                res = fn(*args, **kwargs)
                elapsed = int((time.perf_counter() - t0) * 1000)
                update_job_status(
                    job_id,
                    status="Completed",
                    progress_percent=100,
                    current_step="Completed",
                    result_summary=res,
                    completed=True,
                    duration_ms=elapsed,
                )
                return
            except Exception as exc:
                last_exc = exc
                with db_session() as conn:
                    conn.execute("UPDATE processing_jobs SET retry_count = retry_count + 1 WHERE id = ?", (job_id,))
        elapsed = int((time.perf_counter() - t0) * 1000)
        update_job_status(
            job_id,
            status="Failed",
            progress_percent=100,
            current_step="Failed",
            error_message=str(last_exc),
            completed=True,
            duration_ms=elapsed,
        )

    _LOCAL_EXECUTOR.submit(_runner)
