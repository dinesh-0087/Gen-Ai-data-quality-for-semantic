const TOKEN_KEY = 'semantic_dq_jwt_token';

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

export function buildApiUrl(path: string): string {
  if (path.startsWith('http://') || path.startsWith('https://')) return path;
  return `${API_BASE}${path.startsWith('/') ? path : `/${path}`}`;
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(buildApiUrl(path), { ...options, headers });
  const ct = res.headers.get('content-type') || '';
  const data = ct.includes('application/json') ? await res.json() : await res.text();

  if (!res.ok) {
    const msg =
      typeof data === 'object' && data?.detail
        ? typeof data.detail === 'string'
          ? data.detail
          : data.detail.message || JSON.stringify(data.detail)
        : res.statusText || 'Request failed';
    throw new Error(msg);
  }
  return data as T;
}

export function uploadFilesWithProgress(
  files: File[],
  onProgress: (percent: number) => void
): Promise<{ uploaded: any[]; rejected: any[] }> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', buildApiUrl('/api/datasets/upload'));
    const token = getToken();
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable) {
        onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };
    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText || '{}');
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed);
        } else {
          const msg =
            typeof parsed.detail === 'string'
              ? parsed.detail
              : parsed.detail?.message || parsed.detail?.rejected?.[0]?.error || 'Upload failed';
          reject(new Error(msg));
        }
      } catch {
        reject(new Error('Invalid server response during upload.'));
      }
    };
    xhr.onerror = () => reject(new Error('Network error during upload.'));

    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    xhr.send(fd);
  });
}

export const dqApi = {
  // System
  health: () => apiFetch('/api/health'),
  capabilities: () => apiFetch('/api/capabilities'),

  // Auth
  guestSession: () => apiFetch('/api/auth/guest', { method: 'POST' }),
  login: (email: string, password: string) =>
    apiFetch('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (payload: { email: string; password: string; full_name: string; role?: string }) =>
    apiFetch('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  me: () => apiFetch('/api/auth/me'),
  listUsers: () => apiFetch('/api/auth/users'),
  updateUserRole: (userId: string, role: string, status?: string) =>
    apiFetch(`/api/auth/users/${userId}`, { method: 'PATCH', body: JSON.stringify({ role, status }) }),
  auditLogs: () => apiFetch('/api/auth/audit-logs'),

  // Datasets & Profiling
  supportedFormats: () => apiFetch('/api/datasets/supported-formats'),
  listDatasets: (category?: string) =>
    apiFetch(`/api/datasets${category && category !== 'ALL' ? `?category=${encodeURIComponent(category)}` : ''}`),
  getDataset: (id: string) => apiFetch(`/api/datasets/${id}`),
  rerunProfile: (id: string) => apiFetch(`/api/datasets/${id}/profile`, { method: 'POST' }),
  convertToSemantic: (id: string, payload: any) =>
    apiFetch(`/api/datasets/${id}/convert-semantic`, { method: 'POST', body: JSON.stringify(payload) }),
  getOriginalSignedUrl: (id: string) => apiFetch(`/api/datasets/${id}/signed-url`),
  deleteDataset: (id: string) => apiFetch(`/api/datasets/${id}`, { method: 'DELETE' }),

  // Jobs
  listJobs: (status?: string) =>
    apiFetch(`/api/jobs${status && status !== 'ALL' ? `?status=${encodeURIComponent(status)}` : ''}`),
  cancelJob: (id: string) => apiFetch(`/api/jobs/${id}/cancel`, { method: 'POST' }),

  // Quality Assessment
  runQualityAssessment: (datasetId: string, customShacl?: string) =>
    apiFetch(`/api/quality/${datasetId}/assess`, {
      method: 'POST',
      body: JSON.stringify({ custom_shacl: customShacl || null }),
    }),
  getQualityAssessments: (datasetId: string) => apiFetch(`/api/quality/${datasetId}`),

  // Knowledge Graph
  buildKnowledgeGraph: (datasetId: string) =>
    apiFetch(`/api/knowledge-graph/${datasetId}/build`, { method: 'POST' }),
  getKnowledgeGraph: (datasetId: string) => apiFetch(`/api/knowledge-graph/${datasetId}`),

  // AI Engine
  getAiStatus: () => apiFetch('/api/ai/status'),
  getAiConfig: () => apiFetch('/api/ai/config'),
  updateAiConfig: (payload: any) => apiFetch('/api/ai/config', { method: 'PUT', body: JSON.stringify(payload) }),
  runAiTask: (datasetId: string, taskType: string, question?: string) =>
    apiFetch(`/api/ai/${datasetId}/analyze`, {
      method: 'POST',
      body: JSON.stringify({ task_type: taskType, question }),
    }),
  runDeterministicDiagnostics: (datasetId: string, taskType: string, question?: string) =>
    apiFetch(`/api/ai/${datasetId}/deterministic-diagnostics`, {
      method: 'POST',
      body: JSON.stringify({ task_type: taskType, question }),
    }),
  getAiRuns: (datasetId: string) => apiFetch(`/api/ai/${datasetId}/runs`),

  // Repairs (Document / Structured / Semantic)
  runRepair: (datasetId: string) => apiFetch(`/api/repairs/${datasetId}/run`, { method: 'POST' }),
  getRepairs: (datasetId: string) => apiFetch(`/api/repairs/${datasetId}`),
  getRepairSignedUrl: (resultId: string) => apiFetch(`/api/repairs/results/${resultId}/signed-url`),

  // Multimedia Enhancement
  enhanceImage: (datasetId: string, payload: any) =>
    apiFetch(`/api/media/image/${datasetId}/enhance`, { method: 'POST', body: JSON.stringify(payload) }),
  enhanceAudio: (datasetId: string, payload: any) =>
    apiFetch(`/api/media/audio/${datasetId}/enhance`, { method: 'POST', body: JSON.stringify(payload) }),
  enhanceVideo: (datasetId: string, payload: any) =>
    apiFetch(`/api/media/video/${datasetId}/enhance`, { method: 'POST', body: JSON.stringify(payload) }),

  // Analytics & Reports
  getAnalyticsSummary: () => apiFetch('/api/analytics/summary'),
  generateReport: (datasetId: string, format: string) =>
    apiFetch(`/api/reports/${datasetId}/generate`, { method: 'POST', body: JSON.stringify({ format }) }),
  listReports: () => apiFetch('/api/reports'),
  getReportSignedUrl: (reportId: string) => apiFetch(`/api/reports/${reportId}/signed-url`),
};
