import React, { useEffect, useState } from 'react';
import { ShieldCheck, Play, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { dqApi } from '../lib/api';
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

export const QualityAssessmentPage: React.FC = () => {
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [customShacl, setCustomShacl] = useState('');
  const [showShacl, setShowShacl] = useState(false);
  const [assessments, setAssessments] = useState<any[]>([]);
  const [issues, setIssues] = useState<any[]>([]);
  const [running, setRunning] = useState(false);
  const [severityFilter, setSeverityFilter] = useState('ALL');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    dqApi.listDatasets().then((res) => {
      const list = res.datasets || [];
      setDatasets(list);
      if (list.length > 0) setSelectedId(list[0].id);
    });
  }, []);

  const loadResults = async (id: string) => {
    if (!id) return;
    const res = await dqApi.getQualityAssessments(id);
    setAssessments(res.assessments || []);
    setIssues(res.issues || []);
  };

  useEffect(() => {
    if (selectedId) loadResults(selectedId);
  }, [selectedId]);

  const handleRun = async () => {
    if (!selectedId) return;
    setRunning(true);
    setError(null);
    try {
      await dqApi.runQualityAssessment(selectedId, showShacl ? customShacl : undefined);
      await loadResults(selectedId);
    } catch (err: any) {
      setError(err.message || 'Assessment failed.');
    } finally {
      setRunning(false);
    }
  };

  const latest = assessments[0];
  const latestIssues = latest
    ? issues.filter(
        (i) => i.assessment_id === latest.id && (severityFilter === 'ALL' || i.severity === severityFilter)
      )
    : [];

  const sevTone = (sev: string) => {
    if (sev === 'CRITICAL') return 'danger';
    if (sev === 'HIGH') return 'warning';
    if (sev === 'MEDIUM') return 'lavender';
    return 'blue';
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Quality Assessment Engine"
        subtitle="Deterministic 9-dimension evaluation using Pandas, NumPy, RDFLib, and pySHACL constraint validation."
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
                  {d.original_filename} ({d.file_category})
                </option>
              ))}
            </select>
            <Button size="sm" variant="outline" onClick={() => setShowShacl(!showShacl)}>
              {showShacl ? 'Hide SHACL Shapes' : 'Custom SHACL'}
            </Button>
            <Button
              size="sm"
              onClick={handleRun}
              isLoading={running}
              disabled={!selectedId}
              leftIcon={<Play className="w-3.5 h-3.5" />}
            >
              Run Assessment
            </Button>
          </div>
        }
      />

      {showShacl && (
        <GlassCard className="p-4 space-y-2">
          <label className="block text-xs font-semibold text-ink-800">
            Optional Custom SHACL Shapes (Turtle syntax)
          </label>
          <textarea
            rows={5}
            value={customShacl}
            onChange={(e) => setCustomShacl(e.target.value)}
            placeholder="@prefix sh: <http://www.w3.org/ns/shacl#> ..."
            className="w-full rounded-xl border border-matte-border bg-white p-3 font-mono text-xs"
          />
        </GlassCard>
      )}

      {error && (
        <div className="p-3 rounded-xl bg-status-danger-soft border border-status-danger/20 text-xs text-status-danger">
          {error}
        </div>
      )}

      {!latest ? (
        <EmptyState
          icon={<ShieldCheck className="w-6 h-6" />}
          title="No quality assessment yet for this dataset"
          description="Click Run Assessment to evaluate Completeness, Accuracy, Consistency, Uniqueness, Validity, Timeliness, Semantic consistency, Ontology conformance, and Relationship integrity."
        />
      ) : (
        <div className="space-y-6">
          <GlassCard className="p-6">
            <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-lg font-semibold text-ink-900">
                    Overall Quality Score: {latest.overall_score}%
                  </h2>
                  <Badge tone={latest.overall_score >= 80 ? 'success' : latest.overall_score >= 60 ? 'warning' : 'danger'}>
                    {latest.phase}
                  </Badge>
                </div>
                <p className="text-xs text-ink-600 mt-1">{latest.summary}</p>
              </div>
              <div className="flex gap-2 text-xs">
                <Badge tone="danger">Critical: {latest.critical_issues}</Badge>
                <Badge tone="warning">High: {latest.high_issues}</Badge>
                <Badge tone="lavender">Medium: {latest.medium_issues}</Badge>
                <Badge tone="blue">Low: {latest.low_issues}</Badge>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-5 gap-3">
              {Object.entries(latest.dimension_scores || {}).map(([dim, score]: [string, any]) => (
                <div key={dim} className="p-3 rounded-xl bg-matte-surface border border-matte-border/70">
                  <p className="text-[11px] font-medium text-ink-600 truncate">{dim}</p>
                  <p className="text-lg font-semibold text-ink-900 mt-1">
                    {score === null ? 'N/A' : `${score}%`}
                  </p>
                </div>
              ))}
            </div>

            {latest.shacl_conforms !== null && latest.shacl_conforms !== undefined && (
              <div className="mt-4 p-4 rounded-xl bg-matte-surface border border-matte-border/80 text-xs space-y-2">
                <div className="flex items-center gap-2 font-semibold">
                  {latest.shacl_conforms ? (
                    <CheckCircle2 className="w-4 h-4 text-status-success" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-status-warning" />
                  )}
                  <span>pySHACL Validation: {latest.shacl_conforms ? 'Conforms' : 'Violations Detected'}</span>
                </div>
                {latest.shacl_report && (
                  <pre className="font-mono text-[11px] text-ink-700 overflow-x-auto whitespace-pre-wrap max-h-40">
                    {latest.shacl_report}
                  </pre>
                )}
              </div>
            )}
          </GlassCard>

          <GlassCard>
            <CardHeader>
              <h3 className="text-sm font-semibold text-ink-900">Detected Quality Issues ({latestIssues.length})</h3>
              <select
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="rounded-xl border border-matte-border bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="ALL">All Severities</option>
                <option value="CRITICAL">Critical</option>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
              </select>
            </CardHeader>
            <CardBody className="overflow-x-auto p-0">
              <table className="w-full text-left text-xs">
                <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
                  <tr>
                    <th className="py-2.5 px-4 font-semibold">Severity</th>
                    <th className="py-2.5 px-4 font-semibold">Dimension</th>
                    <th className="py-2.5 px-4 font-semibold">Location</th>
                    <th className="py-2.5 px-4 font-semibold">Description</th>
                    <th className="py-2.5 px-4 font-semibold">Suggested Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-matte-border/60">
                  {latestIssues.map((iss) => (
                    <tr key={iss.id}>
                      <td className="py-2.5 px-4">
                        <Badge tone={sevTone(iss.severity)}>{iss.severity}</Badge>
                      </td>
                      <td className="py-2.5 px-4 font-medium text-ink-900">{iss.dimension}</td>
                      <td className="py-2.5 px-4 font-mono text-[11px] text-ink-600">{iss.affected_location}</td>
                      <td className="py-2.5 px-4 text-ink-800">{iss.issue_description}</td>
                      <td className="py-2.5 px-4 text-ink-600">{iss.suggested_action || '—'}</td>
                    </tr>
                  ))}
                  {latestIssues.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-8 text-center text-ink-500">
                        No issues matching filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </CardBody>
          </GlassCard>
        </div>
      )}
    </div>
  );
};
