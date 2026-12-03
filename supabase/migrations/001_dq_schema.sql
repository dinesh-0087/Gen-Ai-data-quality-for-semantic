-- ==============================================================================
-- Generative AI-Driven Data Quality Assessment for Semantic Web Applications
-- Migration 001: Core Multimodal Data Quality, Semantic Web & Repair Schema
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. User Profiles & RBAC
CREATE TABLE IF NOT EXISTS public.user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_user_id UUID UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'ANALYST' CHECK (role IN ('ADMIN', 'DATA_STEWARD', 'ANALYST', 'VIEWER')),
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'INACTIVE', 'SUSPENDED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 2. Datasets (Original uploaded file metadata & provenance)
CREATE TABLE IF NOT EXISTS public.datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    original_filename TEXT NOT NULL,
    safe_filename TEXT NOT NULL,
    file_category TEXT NOT NULL CHECK (file_category IN ('DOCUMENT', 'STRUCTURED', 'SEMANTIC', 'IMAGE', 'AUDIO', 'VIDEO')),
    file_format TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes >= 0),
    sha256_hash TEXT NOT NULL,
    storage_bucket TEXT NOT NULL DEFAULT 'dq-originals',
    storage_path TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'UPLOADED' CHECK (status IN ('UPLOADED', 'PROFILING', 'PROFILED', 'ASSESSED', 'REPAIRED', 'VERIFIED', 'FAILED')),
    preview_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 3. Dataset Metadata & Profiling Results
CREATE TABLE IF NOT EXISTS public.dataset_metadata (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL UNIQUE REFERENCES public.datasets(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    profile_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    schema_info JSONB NOT NULL DEFAULT '[]'::jsonb,
    statistics JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_text TEXT,
    media_specs JSONB NOT NULL DEFAULT '{}'::jsonb,
    semantic_stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    profiled_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 4. Processing Jobs (Background Queue & Lifecycle Tracking)
CREATE TABLE IF NOT EXISTS public.processing_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    job_type TEXT NOT NULL CHECK (job_type IN ('PROFILE', 'ASSESS', 'KNOWLEDGE_GRAPH', 'AI_ANALYSIS', 'REPAIR', 'ENHANCE', 'VERIFY', 'REPORT', 'FULL_PIPELINE')),
    status TEXT NOT NULL DEFAULT 'Queued' CHECK (status IN ('Queued', 'Uploading', 'Analysing', 'Assessing', 'Repairing', 'Verifying', 'Completed', 'Failed', 'Cancelled')),
    progress_percent INT NOT NULL DEFAULT 0 CHECK (progress_percent >= 0 AND progress_percent <= 100),
    current_step TEXT,
    celery_task_id TEXT,
    idempotency_key TEXT UNIQUE,
    retry_count INT NOT NULL DEFAULT 0,
    error_message TEXT,
    result_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    duration_ms BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 5. Quality Assessments (9-Dimension Deterministic + Semantic Evaluation)
CREATE TABLE IF NOT EXISTS public.quality_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    job_id UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    phase TEXT NOT NULL DEFAULT 'BEFORE_REPAIR' CHECK (phase IN ('BEFORE_REPAIR', 'AFTER_REPAIR')),
    overall_score NUMERIC(5,2) NOT NULL CHECK (overall_score >= 0 AND overall_score <= 100),
    dimension_scores JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_issues INT NOT NULL DEFAULT 0,
    critical_issues INT NOT NULL DEFAULT 0,
    high_issues INT NOT NULL DEFAULT 0,
    medium_issues INT NOT NULL DEFAULT 0,
    low_issues INT NOT NULL DEFAULT 0,
    rules_executed JSONB NOT NULL DEFAULT '[]'::jsonb,
    summary TEXT,
    shacl_conforms BOOLEAN,
    shacl_report TEXT,
    assessed_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 6. Quality Issues (Exact Record / Triple / Media Defect Details)
CREATE TABLE IF NOT EXISTS public.quality_issues (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assessment_id UUID NOT NULL REFERENCES public.quality_assessments(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    dimension TEXT NOT NULL CHECK (dimension IN (
        'Completeness', 'Accuracy', 'Consistency', 'Uniqueness', 'Validity',
        'Timeliness', 'Semantic consistency', 'Ontology conformance', 'Relationship integrity'
    )),
    severity TEXT NOT NULL CHECK (severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')),
    rule_id TEXT NOT NULL,
    affected_location TEXT,
    affected_count INT NOT NULL DEFAULT 1,
    issue_description TEXT NOT NULL,
    sample_value TEXT,
    suggested_action TEXT,
    auto_repairable BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'REPAIRED', 'UNRESOLVED', 'IGNORED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 7. Repair Operations (Individual Auditable Modifications)
CREATE TABLE IF NOT EXISTS public.repair_operations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    job_id UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    pipeline_category TEXT NOT NULL CHECK (pipeline_category IN ('DOCUMENT', 'STRUCTURED', 'SEMANTIC', 'IMAGE', 'AUDIO', 'VIDEO')),
    operation_type TEXT NOT NULL,
    target_location TEXT,
    before_value TEXT,
    after_value TEXT,
    justification TEXT NOT NULL,
    confidence NUMERIC(4,3) CHECK (confidence >= 0 AND confidence <= 1),
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    applied BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 8. Repair Results (Post-Repair Outputs & Verification Metrics)
CREATE TABLE IF NOT EXISTS public.repair_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    job_id UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    output_filename TEXT NOT NULL,
    output_format TEXT NOT NULL,
    storage_bucket TEXT NOT NULL DEFAULT 'dq-processed',
    storage_path TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    original_score NUMERIC(5,2),
    final_score NUMERIC(5,2),
    issues_detected INT NOT NULL DEFAULT 0,
    issues_repaired INT NOT NULL DEFAULT 0,
    issues_remaining INT NOT NULL DEFAULT 0,
    uncertain_corrections INT NOT NULL DEFAULT 0,
    processing_time_ms BIGINT NOT NULL DEFAULT 0,
    model_used TEXT,
    verification_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (verification_status IN ('PASSED', 'PASSED_WITH_WARNINGS', 'FAILED', 'PENDING')),
    verification_details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 9. Knowledge Graphs
CREATE TABLE IF NOT EXISTS public.knowledge_graphs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    triple_count INT NOT NULL DEFAULT 0,
    entity_count INT NOT NULL DEFAULT 0,
    relationship_count INT NOT NULL DEFAULT 0,
    duplicate_entities_detected INT NOT NULL DEFAULT 0,
    missing_relationships_detected INT NOT NULL DEFAULT 0,
    conflicting_relationships_detected INT NOT NULL DEFAULT 0,
    rdf_turtle TEXT,
    quality_report JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 10. Graph Entities
CREATE TABLE IF NOT EXISTS public.graph_entities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id UUID NOT NULL REFERENCES public.knowledge_graphs(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    uri TEXT NOT NULL,
    label TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    properties JSONB NOT NULL DEFAULT '{}'::jsonb,
    provenance_source TEXT NOT NULL,
    provenance_evidence TEXT,
    is_ai_generated BOOLEAN NOT NULL DEFAULT FALSE,
    ai_confidence NUMERIC(4,3),
    validation_status TEXT NOT NULL DEFAULT 'VERIFIED_FROM_SOURCE' CHECK (validation_status IN ('VERIFIED_FROM_SOURCE', 'AI_SUGGESTED_UNVERIFIED', 'CONFLICTING', 'DUPLICATE_CANDIDATE'))
);

-- 11. Graph Relationships
CREATE TABLE IF NOT EXISTS public.graph_relationships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id UUID NOT NULL REFERENCES public.knowledge_graphs(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    source_entity_id UUID NOT NULL REFERENCES public.graph_entities(id) ON DELETE CASCADE,
    target_entity_id UUID NOT NULL REFERENCES public.graph_entities(id) ON DELETE CASCADE,
    predicate_uri TEXT NOT NULL,
    predicate_label TEXT NOT NULL,
    provenance_source TEXT NOT NULL,
    provenance_evidence TEXT,
    is_ai_generated BOOLEAN NOT NULL DEFAULT FALSE,
    ai_confidence NUMERIC(4,3),
    validation_status TEXT NOT NULL DEFAULT 'VERIFIED_FROM_SOURCE' CHECK (validation_status IN ('VERIFIED_FROM_SOURCE', 'AI_SUGGESTED_UNVERIFIED', 'CONFLICTING', 'MISSING_SUGGESTION'))
);

-- 12. AI Model Runs (Provenance, Model Version & License Tracking)
CREATE TABLE IF NOT EXISTS public.ai_model_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID REFERENCES public.datasets(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    task_type TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT,
    model_license TEXT,
    status TEXT NOT NULL CHECK (status IN ('COMPLETED', 'UNAVAILABLE', 'FAILED')),
    prompt_summary TEXT,
    response_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    duration_ms BIGINT NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 13. Generated Reports
CREATE TABLE IF NOT EXISTS public.generated_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    owner_id UUID NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    report_format TEXT NOT NULL CHECK (report_format IN ('PDF', 'CSV', 'XLSX', 'JSON', 'RDF_TTL')),
    storage_bucket TEXT NOT NULL DEFAULT 'dq-reports',
    storage_path TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 14. Audit Logs
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES public.user_profiles(id) ON DELETE SET NULL,
    actor_email TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- 15. System Settings (Model config, retention policies)
CREATE TABLE IF NOT EXISTS public.system_settings (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_by UUID REFERENCES public.user_profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_datasets_owner_created ON public.datasets(owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_datasets_category ON public.datasets(file_category);
CREATE INDEX IF NOT EXISTS idx_jobs_owner_status ON public.processing_jobs(owner_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_dataset ON public.processing_jobs(dataset_id);
CREATE INDEX IF NOT EXISTS idx_assessments_dataset ON public.quality_assessments(dataset_id, assessed_at DESC);
CREATE INDEX IF NOT EXISTS idx_issues_assessment ON public.quality_issues(assessment_id, severity);
CREATE INDEX IF NOT EXISTS idx_repairs_dataset ON public.repair_operations(dataset_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_repair_results_dataset ON public.repair_results(dataset_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kg_dataset ON public.knowledge_graphs(dataset_id);
CREATE INDEX IF NOT EXISTS idx_kg_entities_graph ON public.graph_entities(graph_id, entity_type);
CREATE INDEX IF NOT EXISTS idx_kg_rels_graph ON public.graph_relationships(graph_id);
CREATE INDEX IF NOT EXISTS idx_ai_runs_dataset ON public.ai_model_runs(dataset_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_reports_dataset ON public.generated_reports(dataset_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON public.audit_logs(created_at DESC);
