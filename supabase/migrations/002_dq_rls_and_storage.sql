-- ==============================================================================
-- Generative AI-Driven Data Quality Assessment for Semantic Web Applications
-- Migration 002: Row Level Security (RLS) & Private Storage Buckets
-- ==============================================================================

-- Helper: resolve current user's profile ID from auth.uid()
CREATE OR REPLACE FUNCTION public.current_dq_profile_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
    SELECT id FROM public.user_profiles WHERE auth_user_id = (SELECT auth.uid()) LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.is_dq_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.user_profiles
        WHERE auth_user_id = (SELECT auth.uid())
          AND role = 'ADMIN'
          AND status = 'ACTIVE'
    );
$$;

-- Enable RLS on all tables
ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dataset_metadata ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.processing_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.quality_assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.quality_issues ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.repair_operations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.repair_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.knowledge_graphs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.graph_entities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.graph_relationships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_model_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.generated_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_settings ENABLE ROW LEVEL SECURITY;

-- User Profiles
CREATE POLICY "Users read own profile or admin reads all"
    ON public.user_profiles FOR SELECT TO authenticated
    USING (auth_user_id = (SELECT auth.uid()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Users update own non-role profile"
    ON public.user_profiles FOR UPDATE TO authenticated
    USING (auth_user_id = (SELECT auth.uid()))
    WITH CHECK (
        auth_user_id = (SELECT auth.uid())
        AND role = (SELECT p.role FROM public.user_profiles p WHERE p.auth_user_id = (SELECT auth.uid()))
    );

-- Owner-isolated policies for all dataset/job/assessment/KG/repair/report tables
CREATE POLICY "Owner isolation on datasets"
    ON public.datasets FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on dataset_metadata"
    ON public.dataset_metadata FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on processing_jobs"
    ON public.processing_jobs FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on quality_assessments"
    ON public.quality_assessments FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on quality_issues"
    ON public.quality_issues FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on repair_operations"
    ON public.repair_operations FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on repair_results"
    ON public.repair_results FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on knowledge_graphs"
    ON public.knowledge_graphs FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on graph_entities"
    ON public.graph_entities FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on graph_relationships"
    ON public.graph_relationships FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on ai_model_runs"
    ON public.ai_model_runs FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Owner isolation on generated_reports"
    ON public.generated_reports FOR ALL TO authenticated
    USING (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()))
    WITH CHECK (owner_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

-- Audit Logs (Admin read, authenticated insert for own actions)
CREATE POLICY "Admins read audit logs or users read own"
    ON public.audit_logs FOR SELECT TO authenticated
    USING (actor_id = (SELECT public.current_dq_profile_id()) OR (SELECT public.is_dq_admin()));

CREATE POLICY "Authenticated insert own audit log"
    ON public.audit_logs FOR INSERT TO authenticated
    WITH CHECK (actor_id = (SELECT public.current_dq_profile_id()));

-- System Settings
CREATE POLICY "Authenticated read settings"
    ON public.system_settings FOR SELECT TO authenticated
    USING (true);

CREATE POLICY "Admin write settings"
    ON public.system_settings FOR ALL TO authenticated
    USING ((SELECT public.is_dq_admin()))
    WITH CHECK ((SELECT public.is_dq_admin()));

-- Private Storage Buckets (NEVER public)
INSERT INTO storage.buckets (id, name, public)
VALUES
    ('dq-originals', 'dq-originals', false),
    ('dq-processed', 'dq-processed', false),
    ('dq-reports', 'dq-reports', false)
ON CONFLICT (id) DO NOTHING;

-- Storage RLS: Folder-per-user isolation (<auth_uid>/...)
CREATE POLICY "Users read own private DQ storage"
    ON storage.objects FOR SELECT TO authenticated
    USING (
        bucket_id IN ('dq-originals', 'dq-processed', 'dq-reports')
        AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    );

CREATE POLICY "Users upload to own private DQ storage"
    ON storage.objects FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id IN ('dq-originals', 'dq-processed', 'dq-reports')
        AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    );

CREATE POLICY "Users update own private DQ storage"
    ON storage.objects FOR UPDATE TO authenticated
    USING (
        bucket_id IN ('dq-originals', 'dq-processed', 'dq-reports')
        AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    )
    WITH CHECK (
        bucket_id IN ('dq-originals', 'dq-processed', 'dq-reports')
        AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    );

CREATE POLICY "Users delete own private DQ storage"
    ON storage.objects FOR DELETE TO authenticated
    USING (
        bucket_id IN ('dq-originals', 'dq-processed', 'dq-reports')
        AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    );
