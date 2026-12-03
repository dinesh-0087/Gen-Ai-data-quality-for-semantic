from __future__ import annotations

import os
import secrets
import shutil
from pathlib import Path
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent


def _resolve_ffmpeg() -> str | None:
    configured = os.getenv("FFMPEG_PATH", "").strip()
    if configured and Path(configured).exists():
        return configured
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return None


def _get_or_create_jwt_secret(data_dir: Path) -> str:
    env_secret = os.getenv("JWT_SECRET", "").strip()
    if env_secret and env_secret != "change-this-to-a-64-char-random-secret-in-production" and len(env_secret) >= 32:
        return env_secret
    data_dir.mkdir(parents=True, exist_ok=True)
    secret_file = data_dir / ".jwt_secret"
    if secret_file.exists():
        val = secret_file.read_text(encoding="utf-8").strip()
        if len(val) >= 32:
            return val
    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


class Settings(BaseModel):
    app_title: str = "Generative AI-Driven Data Quality Assessment for Semantic Web Applications"
    app_env: str = os.getenv("APP_ENV", "development")
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    cors_origins: list[str] = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173").split(",")
        if o.strip()
    ]
    allow_vercel: bool = os.getenv("ALLOW_VERCEL", "true").lower() == "true"

    data_dir: Path = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
    sqlite_db_path: Path = Path(os.getenv("SQLITE_DB_PATH", str(BASE_DIR / "data" / "dq_platform.db"))).resolve()
    storage_dir: Path = Path(os.getenv("STORAGE_DIR", str(BASE_DIR / "storage"))).resolve()
    temp_dir: Path = Path(os.getenv("TEMP_DIR", str(BASE_DIR / "data" / "tmp"))).resolve()

    storage_mode: str = os.getenv("STORAGE_MODE", "local")
    database_mode: str = os.getenv("DATABASE_MODE", "sqlite")
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "100"))
    retention_days: int = int(os.getenv("RETENTION_DAYS", "90"))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))

    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_anon_key: str = os.getenv("SUPABASE_ANON_KEY", "")
    supabase_service_role_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    celery_broker_url: str = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
    celery_result_backend: str = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")

    ai_provider: str = os.getenv("AI_PROVIDER", "ollama")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct")
    huggingface_model: str = os.getenv("HUGGINGFACE_MODEL", "Qwen/Qwen2.5-7B-Instruct")
    hf_token: str = os.getenv("HF_TOKEN", "")
    spacy_model: str = os.getenv("SPACY_MODEL", "en_core_web_sm")
    ai_timeout_seconds: int = int(os.getenv("AI_TIMEOUT_SECONDS", "45"))
    fuseki_endpoint: str = os.getenv("FUSEKI_ENDPOINT", "")

    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "10080"))
    jwt_secret: str = ""
    ffmpeg_path: str | None = None


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.storage_dir.mkdir(parents=True, exist_ok=True)
settings.temp_dir.mkdir(parents=True, exist_ok=True)
for bucket in ("dq-originals", "dq-processed", "dq-reports"):
    (settings.storage_dir / bucket).mkdir(parents=True, exist_ok=True)
settings.jwt_secret = _get_or_create_jwt_secret(settings.data_dir)
settings.ffmpeg_path = _resolve_ffmpeg()
