import React, { useEffect, useState } from 'react';
import { Shield, Cpu, Save } from 'lucide-react';
import { dqApi } from '../lib/api';
import { useAuth } from '../contexts/AuthContext';
import { Badge, Button, CardBody, CardHeader, GlassCard, PageHeader } from '../components/ui/DesignSystem';

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const [caps, setCaps] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [provider, setProvider] = useState('ollama');
  const [ollamaUrl, setOllamaUrl] = useState('http://127.0.0.1:11434');
  const [ollamaModel, setOllamaModel] = useState('qwen2.5:7b-instruct');
  const [hfModel, setHfModel] = useState('Qwen/Qwen2.5-3B-Instruct');
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    dqApi.capabilities().then(setCaps);
    dqApi.getAiStatus().then((st) => {
      if (st?.provider) setProvider(st.provider);
      if (st?.configured_model && st.provider === 'ollama') setOllamaModel(st.configured_model);
    });
    dqApi.auditLogs().then((res) => setAuditLogs(res.audit_logs || [])).catch(() => {});
  }, []);

  const canConfigure = user?.role === 'ADMIN' || user?.role === 'DATA_STEWARD' || user?.role === 'ANALYST';

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    try {
      await dqApi.updateAiConfig({
        provider,
        ollama_base_url: ollamaUrl,
        ollama_model: ollamaModel,
        huggingface_model: hfModel,
      });
      setSavedMsg('Open-source AI model configuration saved.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Settings & Security"
        subtitle="Open-source AI model configuration, capability status, RBAC isolation, and security audit trail."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-accent-blue" />
              <h2 className="text-sm font-semibold text-ink-900">Open-Source AI Model Configuration</h2>
            </div>
            <Badge tone="success">No Paid APIs</Badge>
          </CardHeader>
          <CardBody>
            <form onSubmit={handleSave} className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-ink-700 mb-1">AI Provider</label>
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                  disabled={!canConfigure}
                  className="w-full rounded-xl border border-matte-border bg-white px-3 py-2"
                >
                  <option value="ollama">Ollama (Local Open-Weight Server)</option>
                  <option value="huggingface">Hugging Face (Local Transformers)</option>
                </select>
              </div>
              <div>
                <label className="block font-medium text-ink-700 mb-1">Ollama Base URL</label>
                <input
                  value={ollamaUrl}
                  onChange={(e) => setOllamaUrl(e.target.value)}
                  disabled={!canConfigure}
                  className="w-full rounded-xl border border-matte-border bg-white px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium text-ink-700 mb-1">Ollama Model</label>
                <input
                  value={ollamaModel}
                  onChange={(e) => setOllamaModel(e.target.value)}
                  disabled={!canConfigure}
                  className="w-full rounded-xl border border-matte-border bg-white px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium text-ink-700 mb-1">Hugging Face Fallback Model</label>
                <input
                  value={hfModel}
                  onChange={(e) => setHfModel(e.target.value)}
                  disabled={!canConfigure}
                  className="w-full rounded-xl border border-matte-border bg-white px-3 py-2"
                />
              </div>
              {canConfigure && (
                <Button type="submit" size="sm" isLoading={saving} leftIcon={<Save className="w-3.5 h-3.5" />}>
                  Save Model Settings
                </Button>
              )}
              {savedMsg && <p className="text-status-success font-medium">{savedMsg}</p>}
            </form>
          </CardBody>
        </GlassCard>

        <GlassCard>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Shield className="w-4 h-4 text-accent-lavender" />
              <h2 className="text-sm font-semibold text-ink-900">Runtime Capabilities & Isolation</h2>
            </div>
          </CardHeader>
          <CardBody className="space-y-2.5 text-xs">
            <div className="flex justify-between">
              <span className="text-ink-600">Signed in user</span>
              <strong>{user?.email}</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-600">RBAC Role</span>
              <Badge tone="lavender">{user?.role}</Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-600">Celery / Redis Queue</span>
              <Badge tone={caps?.redis_celery_active ? 'success' : 'warning'}>
                {caps?.redis_celery_active ? 'Redis Connected' : 'Local Async Fallback'}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-600">FFmpeg Multimedia</span>
              <Badge tone={caps?.ffmpeg_available ? 'success' : 'warning'}>
                {caps?.ffmpeg_available ? 'Available' : 'Unavailable'}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-600">Max Upload Limit</span>
              <span>{caps?.max_upload_mb ?? 100} MB</span>
            </div>
          </CardBody>
        </GlassCard>
      </div>

      <GlassCard>
        <CardHeader>
          <h2 className="text-sm font-semibold text-ink-900">Security Audit Trail</h2>
          <Badge tone="neutral">{auditLogs.length} events</Badge>
        </CardHeader>
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
              <tr>
                <th className="py-2.5 px-4 font-semibold">Timestamp</th>
                <th className="py-2.5 px-4 font-semibold">Actor</th>
                <th className="py-2.5 px-4 font-semibold">Action</th>
                <th className="py-2.5 px-4 font-semibold">Resource</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-matte-border/60">
              {auditLogs.slice(0, 25).map((log) => (
                <tr key={log.id}>
                  <td className="py-2.5 px-4 text-ink-500">{new Date(log.created_at).toLocaleString()}</td>
                  <td className="py-2.5 px-4 text-ink-800">{log.actor_email}</td>
                  <td className="py-2.5 px-4"><Badge tone="blue">{log.action}</Badge></td>
                  <td className="py-2.5 px-4 text-ink-600">{log.resource_type}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardBody>
      </GlassCard>
    </div>
  );
};
