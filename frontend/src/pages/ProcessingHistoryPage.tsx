import React, { useEffect, useState } from 'react';
import { RefreshCw, XCircle } from 'lucide-react';
import { dqApi } from '../lib/api';
import { ProcessingJob } from '../types';
import {
  Badge,
  Button,
  CardBody,
  CardHeader,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const ProcessingHistoryPage: React.FC = () => {
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [statusFilter, setStatusFilter] = useState('ALL');

  const loadJobs = async () => {
    const res = await dqApi.listJobs(statusFilter);
    setJobs(res.jobs || []);
  };

  useEffect(() => {
    loadJobs();
  }, [statusFilter]);

  const toneFor = (st: string) => {
    if (st === 'Completed') return 'success';
    if (st === 'Failed') return 'danger';
    if (st === 'Cancelled') return 'neutral';
    return 'lavender';
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Processing History"
        subtitle="Audit trail of background profiling, assessment, knowledge graph, AI, repair, and verification jobs."
        actions={
          <div className="flex gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs"
            >
              <option value="ALL">All Statuses</option>
              <option value="Queued">Queued</option>
              <option value="Analysing">Analysing</option>
              <option value="Assessing">Assessing</option>
              <option value="Repairing">Repairing</option>
              <option value="Verifying">Verifying</option>
              <option value="Completed">Completed</option>
              <option value="Failed">Failed</option>
              <option value="Cancelled">Cancelled</option>
            </select>
            <Button size="sm" variant="outline" onClick={loadJobs} leftIcon={<RefreshCw className="w-3.5 h-3.5" />}>
              Refresh
            </Button>
          </div>
        }
      />

      <GlassCard>
        <CardHeader>
          <h2 className="text-sm font-semibold text-ink-900">Job Execution Log</h2>
          <Badge tone="blue">{jobs.length} jobs</Badge>
        </CardHeader>
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
              <tr>
                <th className="py-3 px-4 font-semibold">Dataset</th>
                <th className="py-3 px-4 font-semibold">Job Type</th>
                <th className="py-3 px-4 font-semibold">Status</th>
                <th className="py-3 px-4 font-semibold">Progress</th>
                <th className="py-3 px-4 font-semibold">Step</th>
                <th className="py-3 px-4 font-semibold">Duration</th>
                <th className="py-3 px-4 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-matte-border/60">
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="py-3 px-4 font-medium text-ink-900">{j.original_filename || j.dataset_id}</td>
                  <td className="py-3 px-4">{j.job_type}</td>
                  <td className="py-3 px-4">
                    <Badge tone={toneFor(j.status)}>{j.status}</Badge>
                  </td>
                  <td className="py-3 px-4">{j.progress_percent}%</td>
                  <td className="py-3 px-4 text-ink-600">{j.error_message || j.current_step || '—'}</td>
                  <td className="py-3 px-4 text-ink-600">{j.duration_ms != null ? `${j.duration_ms} ms` : '—'}</td>
                  <td className="py-3 px-4 text-right">
                    {!['Completed', 'Failed', 'Cancelled'].includes(j.status) && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          await dqApi.cancelJob(j.id);
                          await loadJobs();
                        }}
                        leftIcon={<XCircle className="w-3.5 h-3.5 text-status-danger" />}
                      >
                        Cancel
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
              {jobs.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-ink-500">
                    No processing jobs recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardBody>
      </GlassCard>
    </div>
  );
};
