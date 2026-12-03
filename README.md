# Generative AI-Driven Data Quality Assessment for Semantic Web Applications

A standalone, production-oriented multimodal data quality assessment, semantic web validation, interactive Knowledge Graph, open-source Generative AI analysis, automatic repair, multimedia enhancement, and reporting platform.

## Core Modules (15 Navigation Views)

1. **Dashboard** — Live database KPIs and runtime capability status.
2. **Universal Upload** — Multi-file drag-and-drop upload for 25 formats (`PDF`, `DOC`, `DOCX`, `TXT`, `CSV`, `XLS`, `XLSX`, `JSON`, `JSON-LD`, `RDF`, `TTL`, `NT`, `OWL`, `JPG`, `JPEG`, `PNG`, `WEBP`, `MP3`, `WAV`, `M4A`, `FLAC`, `MP4`, `MOV`, `AVI`, `MKV`) with magic-byte validation, macro/executable rejection, SHA-256 checksums, and explicit CSV-to-RDF semantic mapping.
3. **Data Profiling** — Automated statistical, semantic RDF, document, image, audio, and video metadata extraction.
4. **Quality Assessment** — Deterministic 9-dimension evaluation (`Completeness`, `Accuracy`, `Consistency`, `Uniqueness`, `Validity`, `Timeliness`, `Semantic consistency`, `Ontology conformance`, `Relationship integrity`) powered by Pandas, NumPy, RDFLib, and pySHACL.
5. **Knowledge Graph** — Interactive Cytoscape.js graph explorer with entity/relationship extraction, provenance tracking, duplicate/conflict detection, and Turtle export.
6. **AI Analysis** — Configurable open-source Generative AI layer (Ollama / Hugging Face open-weight models; zero paid proprietary APIs; honest unavailable reporting when offline).
7. **AI Repair Studio** — Automatic repair orchestration preserving original files, logging every operation, and executing post-repair verification.
8. **Document & Dataset Cleaning** — Dedicated cleaning pipelines for documents, tabular datasets, and RDF graphs.
9. **Image Enhancement** — OpenCV non-local means denoising, CLAHE brightness/contrast, unsharp sharpening, and Lanczos4 upscaling.
10. **Audio Enhancement** — FFmpeg `afftdn` denoising, 80Hz hum filtering, loudness normalization, and downloadable WAV/MP3 outputs.
11. **Video Enhancement** — FFmpeg `hqdn3d` denoising, aspect-preserving 720p/1080p upscaling, frame-rate interpolation, audio cleanup, and A/V sync checks.
12. **Quality Analytics** — Live database-backed charts (Recharts) for dimensions, severities, before-vs-after scores, and processing history.
13. **Reports & Exports** — Downloadable PDF, CSV, XLSX, JSON, and validated RDF Turtle reports plus repaired/enhanced artifacts via signed URLs.
14. **Processing History** — Background job queue tracker (`Queued`, `Analysing`, `Assessing`, `Repairing`, `Verifying`, `Completed`, `Failed`, `Cancelled`).
15. **Settings** — Open-source AI model configuration, capability status, RBAC info, and security audit trail.

## Quickstart (Local Development)

### 1. Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:3000`. Seeded login accounts:
- Admin: `admin@semanticdq.local` / `Admin@1234`
- Analyst: `analyst@semanticdq.local` / `Analyst@1234`

### 3. Run Automated Tests & Builds
```powershell
cd backend && .\.venv\Scripts\python.exe -m pytest -v
cd frontend && npm run lint && npm run build
```

## Features Requiring Optional External Infrastructure
- **Ollama / Hugging Face GPU LLM Inference**: Install Ollama (`https://ollama.com`) and run `ollama pull qwen2.5:7b-instruct` (or `qwen2.5:3b-instruct` on CPU).
- **Distributed Redis + Celery Queue**: Run Redis (`docker compose up redis worker`) to offload jobs from the in-process worker pool.
- **GPU Multimedia Models (`Real-ESRGAN`, `DeepFilterNet`, `RIFE`)**: Require dedicated NVIDIA CUDA worker nodes; CPU-compatible OpenCV & FFmpeg pipelines are active by default.
- **Apache Jena Fuseki**: Set `FUSEKI_ENDPOINT` in `.env` to mirror generated RDF graphs into a live Fuseki triplestore.
- **Dedicated Supabase Cloud Persistence**: Apply `supabase/migrations/001_dq_schema.sql` and `002_dq_rls_and_storage.sql` to a dedicated Supabase project and configure `.env`.
