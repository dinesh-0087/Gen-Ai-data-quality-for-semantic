export type UserRole = 'ADMIN' | 'DATA_STEWARD' | 'ANALYST' | 'VIEWER';

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  status: string;
  created_at?: string;
}

export type FileCategory = 'DOCUMENT' | 'STRUCTURED' | 'SEMANTIC' | 'IMAGE' | 'AUDIO' | 'VIDEO';

export interface DatasetItem {
  id: string;
  owner_id: string;
  original_filename: string;
  safe_filename: string;
  file_category: FileCategory;
  file_format: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  storage_bucket: string;
  storage_path: string;
  status: string;
  preview: Record<string, any>;
  profile_summary?: Record<string, any>;
  profiled_at?: string;
  latest_score?: number | null;
  created_at: string;
  updated_at: string;
}

export interface DatasetProfile {
  id: string;
  dataset_id: string;
  profile_summary: Record<string, any>;
  schema_info: Array<Record<string, any>>;
  statistics: Record<string, any>;
  extracted_text?: string | null;
  media_specs: Record<string, any>;
  semantic_stats: Record<string, any>;
  profiled_at: string;
}

export interface ProcessingJob {
  id: string;
  dataset_id: string;
  original_filename?: string;
  file_category?: FileCategory;
  file_format?: string;
  job_type: string;
  status: 'Queued' | 'Uploading' | 'Analysing' | 'Assessing' | 'Repairing' | 'Verifying' | 'Completed' | 'Failed' | 'Cancelled';
  progress_percent: number;
  current_step?: string;
  error_message?: string;
  result_summary?: Record<string, any>;
  started_at?: string;
  completed_at?: string;
  duration_ms?: number;
  created_at: string;
}
