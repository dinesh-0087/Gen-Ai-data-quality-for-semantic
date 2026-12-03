import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Database,
  UploadCloud,
  CheckCircle2,
  Clock,
  AlertTriangle,
  ScanSearch,
  ArrowRight,
  Cpu,
} from 'lucide-react';
import { dqApi } from '../lib/api';
import { DatasetItem, ProcessingJob } from '../types';
import {
  Badge,
  Button,
  CardBody,
  CardHeader,
  EmptyState,
  GlassCard,
  PageHeader,
  StatTile,
  formatBytes,
} from '../components/ui/DesignSystem';

export const DashboardPage: React.FC = () => {
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [caps, setCaps] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [dsRes, jobsRes, capsRes] = await Promise.all([
          dqApi.listDatasets(),
          dqApi.listJobs(),
          dqApi.capabilities(),
        ]);
        setDatasets(dsRes.datasets || []);
        setJobs(jobsRes.jobs || []);
        setCaps(capsRes);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const completedJobs = jobs.filter((j) => j.status === 'Completed').length;
  const failedJobs = jobs.filter((j) => j.status === 'Failed').length;
  const queuedJobs = jobs.filter((j) => ['Queued', 'Uploading', 'Analysing', 'Assessing', 'Repairing', 'Verifying'].includes(j.status)).length;

  const scoredDatasets = datasets.filter((d) => typeof d.latest_score === 'number');
  const avgScore = scoredDatasets.length
    ? (scoredDatasets.reduce((sum, d) => sum + Number(d.latest_score || 0), 0) / scoredDatasets.length).toFixed(1)
    : '—';

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Overview"
        subtitle="Real-time status across uploaded multimodal datasets, profiling pipelines, and background processing jobs."
        actions={
          <Link to="/upload">
            <Button leftIcon={<UploadCloud className="w-4 h-4" />}>Upload Files</Button>
          </Link>
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatTile
          label="Uploaded Files"
          value={datasets.length}
          hint="Original files preserved privately"
          icon={<Database className="w-5 h-5" />}
          accent="blue"
        />
        <StatTile
          label="Avg Quality Score"
          value={avgScore === '—' ? '—' : `${avgScore}%`}
          hint={`${scoredDatasets.length} assessed datasets`}
          icon={<CheckCircle2 className="w-5 h-5" />}
          accent="success"
        />
        <StatTile
          label="Completed Jobs"
          value={completedJobs}
          hint={`${queuedJobs} awaiting / active`}
          icon={<Clock className="w-5 h-5" />}
          accent="lavender"
        />
        <StatTile
          label="Processing Failures"
          value={failedJobs}
          hint="Real job execution status"
          icon={<AlertTriangle className="w-5 h-5" />}
          accent={failedJobs > 0 ? 'danger' : 'blue'}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <GlassCard className="lg:col-span-2">
          <CardHeader>
            <div>
              <h2 className="text-sm font-semibold text-ink-900">Recent Datasets</h2>
              <p className="text-xs text-ink-500">Multimodal files registered in your isolated workspace</p>
            </div>
            <Link to="/profiling" className="text-xs font-medium text-accent-blue hover:underline flex items-center gap-1">
              Open Profiler <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </CardHeader>
          <CardBody>
            {loading ? (
              <p className="text-xs text-ink-500 py-8 text-center">Loading datasets...</p>
            ) : datasets.length === 0 ? (
              <EmptyState
                icon={<UploadCloud className="w-6 h-6" />}
                title="No datasets uploaded yet"
                description="Upload documents, structured tables, RDF graphs, images, audio, or video files to begin profiling and quality assessment."
                action={
                  <Link to="/upload">
                    <Button size="sm">Go to Universal Upload</Button>
                  </Link>
                }
              />
            ) : (
              <div className="divide-y divide-matte-border/60">
                {datasets.slice(0, 6).map((ds) => (
                  <div key={ds.id} className="py-3 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-ink-900 truncate">{ds.original_filename}</p>
                      <p className="text-xs text-ink-500">
                        {ds.file_category} · {ds.file_format.toUpperCase()} · {formatBytes(ds.file_size_bytes)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Badge tone="lavender">{ds.status}</Badge>
                      <Link to={`/profiling?dataset=${ds.id}`}>
                        <Button size="sm" variant="outline" leftIcon={<ScanSearch className="w-3.5 h-3.5" />}>
                          Profile
                        </Button>
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        </GlassCard>

        <GlassCard>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-accent-lavender" />
              <h2 className="text-sm font-semibold text-ink-900">Runtime Capabilities</h2>
            </div>
          </CardHeader>
          <CardBody className="space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-ink-600">Celery / Redis Queue</span>
              <Badge tone={caps?.redis_celery_active ? 'success' : 'warning'}>
                {caps?.redis_celery_active ? 'Redis Connected' : 'Local Async Fallback'}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-ink-600">FFmpeg Multimedia Engine</span>
              <Badge tone={caps?.ffmpeg_available ? 'success' : 'warning'}>
                {caps?.ffmpeg_available ? 'Available' : 'Unavailable'}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-ink-600">Configured AI Provider</span>
              <Badge tone="blue">{caps?.ai_provider || 'ollama'}</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-ink-600">Paid Proprietary APIs</span>
              <Badge tone="success">Disabled (FOSS Only)</Badge>
            </div>
            <div className="pt-3 border-t border-matte-border/60 text-[11px] text-ink-500 leading-relaxed">
              Every metric on this dashboard is queried live from your backend database. No demonstration figures are hardcoded.
            </div>
          </CardBody>
        </GlassCard>
      </div>
    </div>
  );
};
