# Installation & Deployment Guide

## 1. Environment Configuration
Copy `.env.example` to `.env` and populate secure secrets (never commit `.env`):
- Set a strong 64-char `JWT_SECRET`
- Configure `CORS_ORIGINS` for your Vercel frontend domain
- Optionally set `REDIS_URL`, `OLLAMA_BASE_URL`, `FUSEKI_ENDPOINT`, and dedicated Supabase credentials (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`).

## 2. Database Setup (Dedicated Supabase Project)
1. Create a new Supabase project.
2. Execute `supabase/migrations/001_dq_schema.sql` in the SQL Editor.
3. Execute `supabase/migrations/002_dq_rls_and_storage.sql` to enable Row Level Security on all 15 tables and provision the 3 private storage buckets (`dq-originals`, `dq-processed`, `dq-reports`).

## 3. Frontend Deployment (Vercel)
- Root Directory: `frontend`
- Build Command: `npm run build`
- Output Directory: `dist`
- Environment Variable: `VITE_API_URL=https://<your-fastapi-service-url>`

## 4. Backend Deployment (Render / Docker)
- `render.yaml` configures `semantic-dq-fastapi` (`rootDir: backend`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- For Redis + Celery + FFmpeg in containers, run:
```bash
docker compose up --build
```
- Note: Free-tier Render instances do not include GPUs. Heavy GPU models (`Real-ESRGAN`, `DeepFilterNet`, `RIFE`, `Ollama 7B+`) should run on a separate GPU worker host when enabled.
