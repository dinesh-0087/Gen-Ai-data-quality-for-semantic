import React, { useEffect, useState } from 'react';
import { Wand2, Download, CheckCircle2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import { dqApi, buildApiUrl } from '../lib/api';
import { DatasetItem } from '../types';
import {
  Badge,
  Button,
  CardBody,
  CardHeader,
  EmptyState,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const AIRepairStudioPage: React.FC = () => {
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [repairData, setRepairData] = useState<{ repair_results: any[]; operations: any[] }>({
    repair_results: [],
    operations: [],
  });
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    dqApi.listDatasets().then((res) => {
      const list: DatasetItem[] = res.datasets || [];
      setDatasets(list);
      if (list.length > 0) setSelectedId(list[0].id);
    });
  }, []);

  const loadRepairs = async (id: string) => {
    if (!id) return;
    const res = await dqApi.getRepairs(id);
    setRepairData(res);
  };

  useEffect(() => {
    if (selectedId) loadRepairs(selectedId);
  }, [selectedId]);

  const selectedDs = datasets.find((d) => d.id === selectedId);
  const isMedia = selectedDs && ['IMAGE', 'AUDIO', 'VIDEO'].includes(selectedDs.file_category);

  const handleRun = async () => {
    if (!selectedId) return;
    setRunning(true);
    setError(null);
    try {
      await dqApi.runRepair(selectedId);
      await loadRepairs(selectedId);
    } catch (err: any) {
      setError(err.message || 'Repair failed.');
    } finally {
      setRunning(false);
    }
  };

  const handleDownload = async (resultId: string) => {
    const res = await dqApi.getRepairSignedUrl(resultId);
    window.open(buildApiUrl(res.download_url), '_blank', 'noopener,noreferrer');
  };

  const latest = repairData.repair_results[0];

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Repair Studio"
        subtitle="Central automatic repair orchestration with original file preservation, post-repair verification, and operation audit logs."
        actions={
          <div className="flex items-center gap-2">
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs"
            >
              <option value="">Select dataset...</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename} ({d.file_category})
                </option>
              ))}
            </select>
            {!isMedia && (
              <Button size="sm" onClick={handleRun} isLoading={running} disabled={!selectedId} leftIcon={<Wand2 className="w-3.5 h-3.5" />}>
                Run Auto-Repair & Verify
              </Button>
            )}
          </div>
        }
      />

      {error && (
        <div className="p-3 rounded-xl bg-status-danger-soft border border-status-danger/20 text-xs text-status-danger">
          {error}
        </div>
      )}

      {isMedia && (
        <GlassCard className="p-6 flex flex-wrap items-center justify-between gap-4">
          <div className="text-xs">
            <p className="font-semibold text-ink-900">Multimedia dataset selected ({selectedDs.file_category})</p>
            <p className="text-ink-600 mt-0.5">Use the dedicated {selectedDs.file_category.toLowerCase()} enhancement studio for resolution, denoising, and playback controls.</p>
          </div>
          <Link to={`/enhance/${selectedDs.file_category.toLowerCase()}`}>
            <Button size="sm">Open {selectedDs.file_category} Enhancement</Button>
          </Link>
        </GlassCard>
      )}

      {latest ? (
        <GlassCard className="p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-5 h-5 text-status-success" />
              <div>
                <h2 className="text-sm font-semibold text-ink-900">
                  Post-Repair Verification: {latest.verification_status}
                </h2>
                <p className="text-xs text-ink-500">
                  Output: {latest.output_filename} · Model: {latest.model_used} · {latest.processing_time_ms} ms
                </p>
              </div>
            </div>
            <Button size="sm" variant="outline" onClick={() => handleDownload(latest.id)} leftIcon={<Download className="w-3.5 h-3.5" />}>
              Download Repaired Output
            </Button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
              <p className="text-ink-500">Original Score</p>
              <p className="text-base font-semibold text-ink-900">{latest.original_score ?? '—'}%</p>
            </div>
            <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
              <p className="text-ink-500">Final Score</p>
              <p className="text-base font-semibold text-status-success">{latest.final_score ?? '—'}%</p>
            </div>
            <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
              <p className="text-ink-500">Detected</p>
              <p className="text-base font-semibold text-ink-900">{latest.issues_detected}</p>
            </div>
            <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
              <p className="text-ink-500">Repaired</p>
              <p className="text-base font-semibold text-accent-blue">{latest.issues_repaired}</p>
            </div>
            <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
              <p className="text-ink-500">Remaining</p>
              <p className="text-base font-semibold text-status-warning">{latest.issues_remaining}</p>
            </div>
            <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
              <p className="text-ink-500">Unresolved / Preserved</p>
              <p className="text-base font-semibold text-accent-lavender">{latest.uncertain_corrections}</p>
            </div>
          </div>
        </GlassCard>
      ) : (
        <EmptyState
          icon={<Wand2 className="w-6 h-6" />}
          title="No repair run executed yet"
          description="Run Auto-Repair & Verify to repair verifiable formatting, duplicate, schema, or SHACL issues while keeping the original file untouched."
        />
      )}

      <GlassCard>
        <CardHeader>
          <h3 className="text-sm font-semibold text-ink-900">Recorded Repair Operations ({repairData.operations.length})</h3>
        </CardHeader>
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
              <tr>
                <th className="py-2.5 px-4 font-semibold">Operation</th>
                <th className="py-2.5 px-4 font-semibold">Target</th>
                <th className="py-2.5 px-4 font-semibold">Before → After</th>
                <th className="py-2.5 px-4 font-semibold">Justification</th>
                <th className="py-2.5 px-4 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-matte-border/60">
              {repairData.operations.map((op) => (
                <tr key={op.id}>
                  <td className="py-2.5 px-4 font-medium text-ink-900">{op.operation_type}</td>
                  <td className="py-2.5 px-4 font-mono text-[11px] text-ink-600">{op.target_location}</td>
                  <td className="py-2.5 px-4 text-ink-700">
                    {op.before_value} → <strong>{op.after_value}</strong>
                  </td>
                  <td className="py-2.5 px-4 text-ink-600">{op.justification}</td>
                  <td className="py-2.5 px-4">
                    <Badge tone={op.applied ? 'success' : 'warning'}>
                      {op.applied ? 'Applied' : 'Preserved (Unverified)'}
                    </Badge>
                  </td>
                </tr>
              ))}
              {repairData.operations.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-ink-500">
                    No repair operations logged yet.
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
