import React, { useEffect, useState } from 'react';
import { Shield, Cpu, Save, Sun, Moon } from 'lucide-react';
import { dqApi } from '../lib/api';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import { Badge, Button, CardBody, CardHeader, GlassCard, PageHeader } from '../components/ui/DesignSystem';

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const { theme, setTheme } = useTheme();
  const [caps, setCaps] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [provider, setProvider] = useState('ollama');
  const [ollamaUrl, setOllamaUrl] = useState('http://127.0.0.1:11434');
  const [ollamaModel, setOllamaModel] = useState('qwen2.5:7b-instruct');
  const [hfModel, setHfModel] = useState('Qwen/Qwen2.5-7B-Instruct');
  const [hfToken, setHfToken] = useState('');
  const [hfConfigured, setHfConfigured] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    dqApi.capabilities().then(setCaps);
    dqApi.getAiConfig().then((res) => {
      const cfg = res?.config || {};
      if (cfg.provider) setProvider(cfg.provider);
      if (cfg.ollama_base_url) setOllamaUrl(cfg.ollama_base_url);
      if (cfg.ollama_model) setOllamaModel(cfg.ollama_model);
      if (cfg.huggingface_model) setHfModel(cfg.huggingface_model);
      setHfConfigured(Boolean(cfg.hf_token_configured));
    });
    dqApi.auditLogs().then((res) => setAuditLogs(res.audit_logs || [])).catch(() => {});
  }, []);

  const canConfigure = user?.role === 'ADMIN' || user?.role === 'DATA_STEWARD' || user?.role === 'ANALYST';

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    try {
      const res = await dqApi.updateAiConfig({
        provider,
        ollama_base_url: ollamaUrl,
        ollama_model: ollamaModel,
        huggingface_model: hfModel,
        hf_token: hfToken || undefined,
      });
      setHfConfigured(Boolean(res?.config?.hf_token_configured));
      setHfToken('');
      setSavedMsg('Open-source AI model configuration saved.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Settings & Security"
        subtitle="Open-source AI model configuration, capability status, workspace isolation, and security audit trail."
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
                  <option value="auto">Auto Cascade (Ollama → HF Open-Weight Router → Built-in Semantic NLP)</option>
                  <option value="builtin_nlp">Built-in Open-Source Semantic NLP Engine (CPU, Zero Key)</option>
                  <option value="huggingface_api">Hugging Face Open-Weight Router (Free HF_TOKEN)</option>
                  <option value="ollama">Ollama (Local / Remote Open-Weight Server)</option>
                </select>
              </div>

              {provider === 'ollama' || provider === 'auto' ? (
                <>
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
                </>
              ) : null}

              {(provider === 'huggingface_api' || provider === 'auto') && (
                <>
                  <div>
                    <label className="block font-medium text-ink-700 mb-1">Open-Weight Hugging Face Model</label>
                    <select
                      value={hfModel}
                      onChange={(e) => setHfModel(e.target.value)}
                      disabled={!canConfigure}
                      className="w-full rounded-xl border border-matte-border bg-white px-3 py-2"
                    >
                      <option value="Qwen/Qwen2.5-7B-Instruct">Qwen/Qwen2.5-7B-Instruct (Apache-2.0)</option>
                      <option value="mistralai/Mistral-7B-Instruct-v0.3">mistralai/Mistral-7B-Instruct-v0.3 (Apache-2.0)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium text-ink-700 mb-1">
                      Hugging Face Token (Optional in Auto Mode) {hfConfigured && <span className="text-status-success">(Configured)</span>}
                    </label>
                    <input
                      type="password"
                      value={hfToken}
                      onChange={(e) => setHfToken(e.target.value)}
                      placeholder={hfConfigured ? 'Leave blank to keep existing token' : 'hf_...'}
                      disabled={!canConfigure}
                      className="w-full rounded-xl border border-matte-border bg-white px-3 py-2"
                    />
                  </div>
                </>
              )}

              {provider === 'builtin_nlp' && (
                <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/80 text-[11px] text-ink-700">
                  Runs 100% locally in-process using open-source <code>scikit-learn</code> TF-IDF cosine retrieval, <code>NetworkX</code> graph topology analytics, and <code>pySHACL</code> rule explanations with zero external API keys.
                </div>
              )}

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
              <span className="text-ink-600">Active Workspace</span>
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
            <div className="pt-3 mt-2 border-t border-matte-border/70 flex items-center justify-between gap-3">
              <div>
                <span className="font-medium text-ink-800 block">Glassmorphism UI Theme</span>
                <span className="text-[11px] text-ink-500">Switch between Warm Light Matte &amp; Obsidian Dark Matte</span>
              </div>
              <div className="inline-flex rounded-xl border border-matte-border p-0.5 bg-matte-subtle/60">
                <button
                  type="button"
                  onClick={() => setTheme('light')}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors ${
                    theme === 'light' ? 'bg-accent-blue text-white shadow-soft-sm' : 'text-ink-600 hover:text-ink-900'
                  }`}
                >
                  <Sun className="w-3 h-3" /> Light
                </button>
                <button
                  type="button"
                  onClick={() => setTheme('dark')}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors ${
                    theme === 'dark' ? 'bg-accent-blue text-white shadow-soft-sm' : 'text-ink-600 hover:text-ink-900'
                  }`}
                >
                  <Moon className="w-3 h-3" /> Dark
                </button>
              </div>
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
