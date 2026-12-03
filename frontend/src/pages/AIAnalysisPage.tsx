import React, { useEffect, useState } from 'react';
import { BrainCircuit, Send, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { dqApi } from '../lib/api';
import { DatasetItem } from '../types';
import {
  Badge,
  Button,
  CardBody,
  CardHeader,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const AIAnalysisPage: React.FC = () => {
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [aiStatus, setAiStatus] = useState<any>(null);
  const [runs, setRuns] = useState<any[]>([]);
  const [taskType, setTaskType] = useState('EXPLAIN_ISSUES');
  const [question, setQuestion] = useState('');
  const [running, setRunning] = useState(false);

  useEffect(() => {
    dqApi.getAiStatus().then(setAiStatus);
    dqApi.listDatasets().then((res) => {
      const list = res.datasets || [];
      setDatasets(list);
      if (list.length > 0) setSelectedId(list[0].id);
    });
  }, []);

  const loadRuns = async (id: string) => {
    if (!id) return;
    const res = await dqApi.getAiRuns(id);
    setRuns(res.runs || []);
  };

  useEffect(() => {
    if (selectedId) loadRuns(selectedId);
  }, [selectedId]);

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId) return;
    setRunning(true);
    try {
      await dqApi.runAiTask(selectedId, taskType, taskType === 'QA' ? question : undefined);
      await loadRuns(selectedId);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Generative AI Analysis"
        subtitle="Configurable open-source AI layer (Ollama / Hugging Face) for issue explanation, semantic diagnostics, and dataset Q&A."
        actions={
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
        }
      />

      {aiStatus && (
        <GlassCard className="p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 text-xs">
            {aiStatus.available ? (
              <CheckCircle2 className="w-5 h-5 text-status-success shrink-0" />
            ) : (
              <AlertTriangle className="w-5 h-5 text-status-warning shrink-0" />
            )}
            <div>
              <p className="font-semibold text-ink-900">
                Provider: {aiStatus.provider} · Model: <code>{aiStatus.configured_model}</code> ({aiStatus.model_license})
              </p>
              <p className="text-ink-600 mt-0.5">
                {aiStatus.available
                  ? 'Local open-source model server reachable and ready.'
                  : aiStatus.error || 'Configured open-source model server is unavailable; paid APIs are disabled.'}
              </p>
            </div>
          </div>
          <Badge tone={aiStatus.available ? 'success' : 'warning'}>
            {aiStatus.available ? 'Model Ready' : 'Model Unavailable'}
          </Badge>
        </GlassCard>
      )}

      <GlassCard className="p-6">
        <form onSubmit={handleRun} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-ink-700 mb-1">AI Task</label>
              <select
                value={taskType}
                onChange={(e) => setTaskType(e.target.value)}
                className="w-full rounded-xl border border-matte-border bg-white px-3 py-2 text-xs"
              >
                <option value="EXPLAIN_ISSUES">Explain Issues & Root Causes</option>
                <option value="ANALYZE_SEMANTICS">Analyze Semantic & Graph Inconsistencies</option>
                <option value="EXECUTIVE_SUMMARY">Generate Assessment Summary</option>
                <option value="QA">Ask Question About Dataset</option>
              </select>
            </div>
            {taskType === 'QA' && (
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-ink-700 mb-1">Question</label>
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  required
                  placeholder="e.g. Which columns or RDF triples need manual verification?"
                  className="w-full rounded-xl border border-matte-border bg-white px-3 py-2 text-xs"
                />
              </div>
            )}
          </div>
          <Button type="submit" isLoading={running} disabled={!selectedId} leftIcon={<Send className="w-3.5 h-3.5" />}>
            Run Open-Source AI Inference
          </Button>
        </form>
      </GlassCard>

      <GlassCard>
        <CardHeader>
          <div className="flex items-center gap-2">
            <BrainCircuit className="w-4 h-4 text-accent-lavender" />
            <h2 className="text-sm font-semibold text-ink-900">AI Model Execution Provenance ({runs.length})</h2>
          </div>
        </CardHeader>
        <CardBody className="space-y-3">
          {runs.length === 0 ? (
            <p className="text-xs text-ink-500">No AI model runs recorded for this dataset yet.</p>
          ) : (
            runs.map((run) => (
              <div key={run.id} className="p-4 rounded-xl bg-matte-surface border border-matte-border/80 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge tone="blue">{run.task_type}</Badge>
                    <Badge tone={run.status === 'COMPLETED' ? 'success' : 'warning'}>{run.status}</Badge>
                    <span className="font-mono text-ink-700">
                      {run.provider}/{run.model_name} ({run.model_version}, {run.model_license})
                    </span>
                  </div>
                  <span className="text-ink-500">{run.duration_ms} ms</span>
                </div>
                {run.status === 'COMPLETED' ? (
                  <p className="text-ink-900 whitespace-pre-wrap leading-relaxed">{run.response_json?.answer}</p>
                ) : (
                  <p className="text-status-warning">{run.error_message}</p>
                )}
              </div>
            ))
          )}
        </CardBody>
      </GlassCard>
    </div>
  );
};
