from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import bcrypt

from .config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings.sqlite_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS user_profiles (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'ANALYST' CHECK (role IN ('ADMIN', 'DATA_STEWARD', 'ANALYST', 'VIEWER')),
                status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'INACTIVE', 'SUSPENDED')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS datasets (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                original_filename TEXT NOT NULL,
                safe_filename TEXT NOT NULL,
                file_category TEXT NOT NULL CHECK (file_category IN ('DOCUMENT', 'STRUCTURED', 'SEMANTIC', 'IMAGE', 'AUDIO', 'VIDEO')),
                file_format TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                sha256_hash TEXT NOT NULL,
                storage_bucket TEXT NOT NULL DEFAULT 'dq-originals',
                storage_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'UPLOADED',
                preview_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS dataset_metadata (
                id TEXT PRIMARY KEY,
                dataset_id TEXT UNIQUE NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                profile_summary TEXT NOT NULL DEFAULT '{}',
                schema_info TEXT NOT NULL DEFAULT '[]',
                statistics TEXT NOT NULL DEFAULT '{}',
                extracted_text TEXT,
                media_specs TEXT NOT NULL DEFAULT '{}',
                semantic_stats TEXT NOT NULL DEFAULT '{}',
                profiled_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS processing_jobs (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                job_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Queued',
                progress_percent INTEGER NOT NULL DEFAULT 0,
                current_step TEXT,
                celery_task_id TEXT,
                idempotency_key TEXT UNIQUE,
                retry_count INTEGER NOT NULL DEFAULT 0,
                error_message TEXT,
                result_summary TEXT NOT NULL DEFAULT '{}',
                started_at TEXT,
                completed_at TEXT,
                duration_ms INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quality_assessments (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                job_id TEXT REFERENCES processing_jobs(id) ON DELETE SET NULL,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                phase TEXT NOT NULL DEFAULT 'BEFORE_REPAIR',
                overall_score REAL NOT NULL,
                dimension_scores TEXT NOT NULL DEFAULT '{}',
                total_issues INTEGER NOT NULL DEFAULT 0,
                critical_issues INTEGER NOT NULL DEFAULT 0,
                high_issues INTEGER NOT NULL DEFAULT 0,
                medium_issues INTEGER NOT NULL DEFAULT 0,
                low_issues INTEGER NOT NULL DEFAULT 0,
                rules_executed TEXT NOT NULL DEFAULT '[]',
                summary TEXT,
                shacl_conforms INTEGER,
                shacl_report TEXT,
                assessed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quality_issues (
                id TEXT PRIMARY KEY,
                assessment_id TEXT NOT NULL REFERENCES quality_assessments(id) ON DELETE CASCADE,
                dataset_id TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                dimension TEXT NOT NULL,
                severity TEXT NOT NULL,
                rule_id TEXT NOT NULL,
                affected_location TEXT,
                affected_count INTEGER NOT NULL DEFAULT 1,
                issue_description TEXT NOT NULL,
                sample_value TEXT,
                suggested_action TEXT,
                auto_repairable INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'OPEN',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS repair_operations (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                job_id TEXT REFERENCES processing_jobs(id) ON DELETE SET NULL,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                pipeline_category TEXT NOT NULL,
                operation_type TEXT NOT NULL,
                target_location TEXT,
                before_value TEXT,
                after_value TEXT,
                justification TEXT NOT NULL,
                confidence REAL,
                verified INTEGER NOT NULL DEFAULT 0,
                applied INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS repair_results (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                job_id TEXT REFERENCES processing_jobs(id) ON DELETE SET NULL,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                output_filename TEXT NOT NULL,
                output_format TEXT NOT NULL,
                storage_bucket TEXT NOT NULL DEFAULT 'dq-processed',
                storage_path TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL DEFAULT 0,
                original_score REAL,
                final_score REAL,
                issues_detected INTEGER NOT NULL DEFAULT 0,
                issues_repaired INTEGER NOT NULL DEFAULT 0,
                issues_remaining INTEGER NOT NULL DEFAULT 0,
                uncertain_corrections INTEGER NOT NULL DEFAULT 0,
                processing_time_ms INTEGER NOT NULL DEFAULT 0,
                model_used TEXT,
                verification_status TEXT NOT NULL DEFAULT 'PENDING',
                verification_details TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS knowledge_graphs (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                triple_count INTEGER NOT NULL DEFAULT 0,
                entity_count INTEGER NOT NULL DEFAULT 0,
                relationship_count INTEGER NOT NULL DEFAULT 0,
                duplicate_entities_detected INTEGER NOT NULL DEFAULT 0,
                missing_relationships_detected INTEGER NOT NULL DEFAULT 0,
                conflicting_relationships_detected INTEGER NOT NULL DEFAULT 0,
                rdf_turtle TEXT,
                quality_report TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS graph_entities (
                id TEXT PRIMARY KEY,
                graph_id TEXT NOT NULL REFERENCES knowledge_graphs(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                uri TEXT NOT NULL,
                label TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                properties TEXT NOT NULL DEFAULT '{}',
                provenance_source TEXT NOT NULL,
                provenance_evidence TEXT,
                is_ai_generated INTEGER NOT NULL DEFAULT 0,
                ai_confidence REAL,
                validation_status TEXT NOT NULL DEFAULT 'VERIFIED_FROM_SOURCE'
            );

            CREATE TABLE IF NOT EXISTS graph_relationships (
                id TEXT PRIMARY KEY,
                graph_id TEXT NOT NULL REFERENCES knowledge_graphs(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                source_entity_id TEXT NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
                target_entity_id TEXT NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
                predicate_uri TEXT NOT NULL,
                predicate_label TEXT NOT NULL,
                provenance_source TEXT NOT NULL,
                provenance_evidence TEXT,
                is_ai_generated INTEGER NOT NULL DEFAULT 0,
                ai_confidence REAL,
                validation_status TEXT NOT NULL DEFAULT 'VERIFIED_FROM_SOURCE'
            );

            CREATE TABLE IF NOT EXISTS ai_model_runs (
                id TEXT PRIMARY KEY,
                dataset_id TEXT REFERENCES datasets(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                task_type TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                model_version TEXT,
                model_license TEXT,
                status TEXT NOT NULL,
                prompt_summary TEXT,
                response_json TEXT NOT NULL DEFAULT '{}',
                duration_ms INTEGER NOT NULL DEFAULT 0,
                error_message TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS generated_reports (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL REFERENCES user_profiles(id) ON DELETE CASCADE,
                report_format TEXT NOT NULL,
                storage_bucket TEXT NOT NULL DEFAULT 'dq-reports',
                storage_path TEXT NOT NULL,
                filename TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL DEFAULT 0,
                summary_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                actor_id TEXT REFERENCES user_profiles(id) ON DELETE SET NULL,
                actor_email TEXT NOT NULL,
                action TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                resource_id TEXT,
                details TEXT NOT NULL DEFAULT '{}',
                ip_address TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS system_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT '{}',
                updated_by TEXT REFERENCES user_profiles(id) ON DELETE SET NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_datasets_owner ON datasets(owner_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_jobs_owner ON processing_jobs(owner_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_assessments_dataset ON quality_assessments(dataset_id, assessed_at DESC);
            CREATE INDEX IF NOT EXISTS idx_issues_assessment ON quality_issues(assessment_id, severity);
            CREATE INDEX IF NOT EXISTS idx_repairs_dataset ON repair_operations(dataset_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_kg_dataset ON knowledge_graphs(dataset_id);
            """
        )

        # Seed default settings if absent
        existing_ai_cfg = conn.execute("SELECT key FROM system_settings WHERE key = 'ai_config'").fetchone()
        if not existing_ai_cfg:
            now = utc_now()
            conn.execute(
                "INSERT INTO system_settings (key, value, updated_at) VALUES (?, ?, ?)",
                (
                    "ai_config",
                    json.dumps(
                        {
                            "provider": settings.ai_provider,
                            "ollama_base_url": settings.ollama_base_url,
                            "ollama_model": settings.ollama_model,
                            "huggingface_model": settings.huggingface_model,
                            "spacy_model": settings.spacy_model,
                            "allow_paid_apis": False,
                        }
                    ),
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO system_settings (key, value, updated_at) VALUES (?, ?, ?)",
                (
                    "retention_policy",
                    json.dumps(
                        {
                            "retention_days": settings.retention_days,
                            "max_upload_mb": settings.max_upload_mb,
                            "auto_cleanup_temp": True,
                        }
                    ),
                    now,
                ),
            )

        # Seed default Admin and Analyst accounts once if user_profiles is empty
        user_count = conn.execute("SELECT COUNT(*) as c FROM user_profiles").fetchone()["c"]
        if user_count == 0:
            now = utc_now()
            admin_hash = bcrypt.hashpw(b"Admin@1234", bcrypt.gensalt()).decode("utf-8")
            analyst_hash = bcrypt.hashpw(b"Analyst@1234", bcrypt.gensalt()).decode("utf-8")
            conn.execute(
                """
                INSERT INTO user_profiles (id, email, password_hash, full_name, role, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'ADMIN', 'ACTIVE', ?, ?)
                """,
                (str(uuid.uuid4()), "admin@semanticdq.local", admin_hash, "Platform Administrator", now, now),
            )
            conn.execute(
                """
                INSERT INTO user_profiles (id, email, password_hash, full_name, role, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'ANALYST', 'ACTIVE', ?, ?)
                """,
                (str(uuid.uuid4()), "analyst@semanticdq.local", analyst_hash, "Semantic Data Analyst", now, now),
            )


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)
