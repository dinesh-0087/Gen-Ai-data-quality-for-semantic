from __future__ import annotations

from contextlib import asynccontextmanager
import json
import re
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from .celery_app import is_redis_available
from .config import settings
from .db import db_session, init_db
from .routers import ai, analytics, auth, datasets, jobs, knowledge_graph, media, quality, repairs, reports
from .security import limiter


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.app_title,
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
def rate_limit_handler(_request: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"detail": f"Rate limit exceeded: {exc.detail}"})


app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https://[a-z0-9-]+(\.[a-z0-9-]+)*\.vercel\.app$" if settings.allow_vercel else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "title": settings.app_title,
        "database_mode": settings.database_mode,
        "storage_mode": settings.storage_mode,
        "redis_connected": is_redis_available(),
        "ffmpeg_available": bool(settings.ffmpeg_path),
    }


@app.get("/api/capabilities")
def capabilities():
    with db_session() as conn:
        row = conn.execute("SELECT value FROM system_settings WHERE key = 'ai_config'").fetchone()
        ai_cfg = json.loads(row["value"]) if row else {}
    return {
        "title": settings.app_title,
        "redis_celery_active": is_redis_available(),
        "ffmpeg_available": bool(settings.ffmpeg_path),
        "ffmpeg_path": "configured" if settings.ffmpeg_path else None,
        "ai_provider": ai_cfg.get("provider", settings.ai_provider),
        "ollama_model": ai_cfg.get("ollama_model", settings.ollama_model),
        "max_upload_mb": settings.max_upload_mb,
        "paid_apis_enabled": False,
    }


app.include_router(auth.router)
app.include_router(datasets.router)
app.include_router(jobs.router)
app.include_router(quality.router)
app.include_router(knowledge_graph.router)
app.include_router(ai.router)
app.include_router(repairs.router)
app.include_router(media.router)
app.include_router(analytics.router)
app.include_router(reports.router)
