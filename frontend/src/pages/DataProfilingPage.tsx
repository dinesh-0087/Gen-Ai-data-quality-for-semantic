import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { RefreshCw, ScanSearch } from 'lucide-react';
import { dqApi } from '../lib/api';
import { DatasetItem, DatasetProfile } from '../types';
import {
  Badge,
  Button,
  CardBody,
  CardHeader,
  EmptyState,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const DataProfilingPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>(searchParams.get('dataset') || '');
  const [detail, setDetail] = useState<{ dataset: DatasetItem; profile: DatasetProfile | null } | null>(null);
  const [rerunning, setRerunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    dqApi.listDatasets().then((res) => {
      const list: DatasetItem[] = res.datasets || [];
      setDatasets(list);
      if (!selectedId && list.length > 0) {
        setSelectedId(list[0].id);
      }
    }).catch((err: any) => setError(err?.message || 'Failed to load datasets.'));
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    setError(null);
    dqApi.getDataset(selectedId)
      .then((res) => setDetail({ dataset: res.dataset, profile: res.profile }))
      .catch((err: any) => setError(err?.message || 'Failed to load dataset profile.'));
  }, [selectedId]);

  const handleRerun = async () => {
    if (!selectedId) return;
    setRerunning(true);
    setError(null);
    try {
      const res = await dqApi.rerunProfile(selectedId);
      setDetail((prev) => (prev ? { ...prev, profile: res.profile } : prev));
    } catch (err: any) {
      setError(err?.message || 'Profiling failed.');
    } finally {
      setRerunning(false);
    }
  };

  const prof = detail?.profile;
  const ds = detail?.dataset;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Profiling Engine"
        subtitle="Automatic statistical, semantic, document, and multimedia profiling stored against each dataset."
        actions={
          <div className="flex items-center gap-2">
            <select
              value={selectedId}
              onChange={(e) => {
                setSelectedId(e.target.value);
                setSearchParams({ dataset: e.target.value });
              }}
              className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs text-ink-900"
            >
              <option value="">Select dataset...</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename} ({d.file_category})
                </option>
              ))}
            </select>
            <Button
              size="sm"
              variant="outline"
              onClick={handleRerun}
              isLoading={rerunning}
              disabled={!selectedId}
              leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
            >
              Re-profile
            </Button>
          </div>
        }
      />

      {error && (
        <div className="p-3 rounded-xl bg-status-danger-soft border border-status-danger/25 text-xs text-status-danger">
          {error}
        </div>
      )}

      {!ds || !prof ? (
        <EmptyState
          icon={<ScanSearch className="w-6 h-6" />}
          title={ds && !prof ? `Profile not generated yet for "${ds.original_filename}"` : 'Select a dataset to inspect its profile'}
          description={
            ds && !prof
              ? 'Click Generate Profile Now to compute structural statistics, semantic triples, text extraction, or multimedia metrics.'
              : 'Upload any supported file on the Universal Upload page to generate structural, semantic, or multimedia profiling metrics.'
          }
          action={
            ds ? (
              <Button size="sm" onClick={handleRerun} isLoading={rerunning} leftIcon={<RefreshCw className="w-3.5 h-3.5" />}>
                Generate Profile Now
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-6">
          <GlassCard className="p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h2 className="text-base font-semibold text-ink-900">{ds.original_filename}</h2>
                <p className="text-xs text-ink-500">
                  Category: {ds.file_category} · Format: {ds.file_format.toUpperCase()} · Profiled at{' '}
                  {new Date(prof.profiled_at).toLocaleString()}
                </p>
              </div>
              <Badge tone="blue">{ds.status}</Badge>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {Object.entries(prof.profile_summary).map(([k, v]) => (
                <div key={k} className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
                  <p className="text-[11px] text-ink-500 uppercase">{k.replace(/_/g, ' ')}</p>
                  <p className="text-sm font-semibold text-ink-900 mt-1 break-all">
                    {Array.isArray(v) ? v.join(', ') : typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v)}
                  </p>
                </div>
              ))}
            </div>
          </GlassCard>

          {prof.schema_info && prof.schema_info.length > 0 && (
            <GlassCard>
              <CardHeader>
                <h3 className="text-sm font-semibold text-ink-900">Schema & Column / Property Analysis</h3>
              </CardHeader>
              <CardBody className="overflow-x-auto p-0">
                <table className="w-full text-left text-xs">
                  <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
                    <tr>
                      {Object.keys(prof.schema_info[0]).map((colKey) => (
                        <th key={colKey} className="py-2.5 px-4 font-semibold capitalize">
                          {colKey.replace(/_/g, ' ')}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-matte-border/60">
                    {prof.schema_info.map((row, idx) => (
                      <tr key={idx}>
                        {Object.keys(prof.schema_info[0]).map((k) => (
                          <td key={k} className="py-2.5 px-4 text-ink-800">
                            {typeof row[k] === 'object' ? JSON.stringify(row[k]) : String(row[k] ?? '—')}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardBody>
            </GlassCard>
          )}

          {prof.extracted_text && (
            <GlassCard>
              <CardHeader>
                <h3 className="text-sm font-semibold text-ink-900">Extracted Document Text (Read-Only Untrusted Preview)</h3>
              </CardHeader>
              <CardBody>
                <pre className="text-xs font-mono bg-matte-surface p-4 rounded-xl border border-matte-border max-h-80 overflow-y-auto whitespace-pre-wrap text-ink-800">
                  {prof.extracted_text}
                </pre>
              </CardBody>
            </GlassCard>
          )}

          {prof.semantic_stats && Object.keys(prof.semantic_stats).length > 0 && (
            <GlassCard>
              <CardHeader>
                <h3 className="text-sm font-semibold text-ink-900">Semantic RDF Vocabulary & Ontology Breakdown</h3>
              </CardHeader>
              <CardBody>
                <pre className="text-xs font-mono bg-matte-surface p-4 rounded-xl border border-matte-border max-h-80 overflow-auto text-ink-800">
                  {JSON.stringify(prof.semantic_stats, null, 2)}
                </pre>
              </CardBody>
            </GlassCard>
          )}
        </div>
      )}
    </div>
  );
};
