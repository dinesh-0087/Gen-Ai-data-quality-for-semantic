import React, { useEffect, useState } from 'react';
import { FileDown, Download, Plus } from 'lucide-react';
import { dqApi, buildApiUrl } from '../lib/api';
import { DatasetItem } from '../types';
import {
  Badge,
  Button,
  CardBody,
  CardHeader,
  GlassCard,
  PageHeader,
  formatBytes,
} from '../components/ui/DesignSystem';

export const ReportsExportsPage: React.FC = () => {
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [format, setFormat] = useState('PDF');
  const [reports, setReports] = useState<any[]>([]);
  const [artifacts, setArtifacts] = useState<any[]>([]);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const [dsRes, repRes] = await Promise.all([dqApi.listDatasets(), dqApi.listReports()]);
    const list = dsRes.datasets || [];
    setDatasets(list);
    if (!selectedId && list.length > 0) setSelectedId(list[0].id);
    setReports(repRes.reports || []);
    setArtifacts(repRes.processed_artifacts || []);
  };

  useEffect(() => {
    load();
  }, []);

  const handleGenerate = async () => {
    if (!selectedId) return;
    setGenerating(true);
    setError(null);
    try {
      await dqApi.generateReport(selectedId, format);
      await load();
    } catch (err: any) {
      setError(err.message || 'Could not generate report.');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Exports"
        subtitle="Generate and download PDF, CSV, Excel, JSON, and validated RDF reports along with cleaned & enhanced artifacts."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs"
            >
              <option value="">Select dataset...</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename}
                </option>
              ))}
            </select>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value)}
              className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs"
            >
              <option value="PDF">PDF Report</option>
              <option value="CSV">CSV Report</option>
              <option value="XLSX">Excel (.xlsx) Report</option>
              <option value="JSON">JSON Report</option>
              <option value="RDF_TTL">Validated RDF (.ttl)</option>
            </select>
            <Button size="sm" onClick={handleGenerate} isLoading={generating} disabled={!selectedId} leftIcon={<Plus className="w-3.5 h-3.5" />}>
              Generate Report
            </Button>
          </div>
        }
      />

      {error && (
        <div className="p-3 rounded-xl bg-status-danger-soft border border-status-danger/20 text-xs text-status-danger">
          {error}
        </div>
      )}

      <GlassCard>
        <CardHeader>
          <div className="flex items-center gap-2">
            <FileDown className="w-4 h-4 text-accent-blue" />
            <h2 className="text-sm font-semibold text-ink-900">Generated Quality Reports ({reports.length})</h2>
          </div>
        </CardHeader>
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
              <tr>
                <th className="py-2.5 px-4 font-semibold">Report File</th>
                <th className="py-2.5 px-4 font-semibold">Source Dataset</th>
                <th className="py-2.5 px-4 font-semibold">Format</th>
                <th className="py-2.5 px-4 font-semibold">Score Improvement</th>
                <th className="py-2.5 px-4 font-semibold text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-matte-border/60">
              {reports.map((r) => (
                <tr key={r.id}>
                  <td className="py-2.5 px-4 font-medium text-ink-900">{r.filename}</td>
                  <td className="py-2.5 px-4 text-ink-600">{r.original_filename}</td>
                  <td className="py-2.5 px-4"><Badge tone="blue">{r.report_format}</Badge></td>
                  <td className="py-2.5 px-4 text-ink-700">
                    {r.summary_json?.original_score ?? '—'} → {r.summary_json?.final_score ?? '—'}
                  </td>
                  <td className="py-2.5 px-4 text-right">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        const s = await dqApi.getReportSignedUrl(r.id);
                        window.open(buildApiUrl(s.download_url), '_blank', 'noopener,noreferrer');
                      }}
                      leftIcon={<Download className="w-3.5 h-3.5" />}
                    >
                      Download
                    </Button>
                  </td>
                </tr>
              ))}
              {reports.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-ink-500">
                    No reports generated yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardBody>
      </GlassCard>

      <GlassCard>
        <CardHeader>
          <h2 className="text-sm font-semibold text-ink-900">Cleaned Datasets & Enhanced Media Outputs ({artifacts.length})</h2>
        </CardHeader>
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
              <tr>
                <th className="py-2.5 px-4 font-semibold">Output Filename</th>
                <th className="py-2.5 px-4 font-semibold">Category</th>
                <th className="py-2.5 px-4 font-semibold">Size</th>
                <th className="py-2.5 px-4 font-semibold">Verification</th>
                <th className="py-2.5 px-4 font-semibold text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-matte-border/60">
              {artifacts.map((a) => (
                <tr key={a.id}>
                  <td className="py-2.5 px-4 font-medium text-ink-900">{a.output_filename}</td>
                  <td className="py-2.5 px-4"><Badge tone="lavender">{a.file_category}</Badge></td>
                  <td className="py-2.5 px-4 text-ink-600">{formatBytes(a.file_size_bytes)}</td>
                  <td className="py-2.5 px-4">
                    <Badge tone={a.verification_status === 'PASSED' ? 'success' : 'warning'}>{a.verification_status}</Badge>
                  </td>
                  <td className="py-2.5 px-4 text-right">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        const s = await dqApi.getRepairSignedUrl(a.id);
                        window.open(buildApiUrl(s.download_url), '_blank', 'noopener,noreferrer');
                      }}
                      leftIcon={<Download className="w-3.5 h-3.5" />}
                    >
                      Download
                    </Button>
                  </td>
                </tr>
              ))}
              {artifacts.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-ink-500">
                    No repaired or enhanced files produced yet.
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
