import React, { useEffect, useState } from 'react';
import { Music, Sparkles, Download } from 'lucide-react';
import { dqApi, buildApiUrl } from '../lib/api';
import { DatasetItem } from '../types';
import {
  Badge,
  Button,
  EmptyState,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const AudioEnhancementPage: React.FC = () => {
  const [audios, setAudios] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [denoise, setDenoise] = useState(true);
  const [humRemoval, setHumRemoval] = useState(true);
  const [normalize, setNormalize] = useState(true);
  const [outputFormat, setOutputFormat] = useState<'wav' | 'mp3'>('wav');
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [beforeUrl, setBeforeUrl] = useState('');
  const [afterUrl, setAfterUrl] = useState('');

  useEffect(() => {
    dqApi.listDatasets('AUDIO').then((res) => {
      const list = res.datasets || [];
      setAudios(list);
      if (list.length > 0) setSelectedId(list[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    dqApi.getOriginalSignedUrl(selectedId).then((r) => setBeforeUrl(buildApiUrl(r.download_url)));
    dqApi.getRepairs(selectedId).then(async (rep) => {
      const latest = rep.repair_results?.[0];
      if (latest) {
        const s = await dqApi.getRepairSignedUrl(latest.id);
        setAfterUrl(buildApiUrl(s.download_url));
        setResult({
          repair_result: latest,
          before: latest.verification_details?.before_measurements,
          after: latest.verification_details?.after_measurements,
        });
      } else {
        setAfterUrl('');
        setResult(null);
      }
    });
  }, [selectedId]);

  const handleEnhance = async () => {
    if (!selectedId) return;
    setRunning(true);
    try {
      const res = await dqApi.enhanceAudio(selectedId, {
        denoise,
        hum_removal: humRemoval,
        normalize,
        output_format: outputFormat,
      });
      setResult(res);
      const s = await dqApi.getRepairSignedUrl(res.repair_result.id);
      setAfterUrl(buildApiUrl(s.download_url));
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Audio Enhancement Studio"
        subtitle="FFmpeg spectral denoising, mains hum removal, loudness normalization, clipping verification, and WAV/MP3 export."
        actions={
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs"
          >
            <option value="">Select audio...</option>
            {audios.map((d) => (
              <option key={d.id} value={d.id}>
                {d.original_filename}
              </option>
            ))}
          </select>
        }
      />

      {audios.length === 0 ? (
        <EmptyState
          icon={<Music className="w-6 h-6" />}
          title="No audio files uploaded yet"
          description="Upload MP3, WAV, M4A, or FLAC audio files in Universal Upload to denoise and normalize."
        />
      ) : (
        <>
          <GlassCard className="p-5 flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={denoise} onChange={(e) => setDenoise(e.target.checked)} />
                Background Noise Removal
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={humRemoval} onChange={(e) => setHumRemoval(e.target.checked)} />
                Hum Reduction (80Hz HPF)
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={normalize} onChange={(e) => setNormalize(e.target.checked)} />
                Loudness Normalization
              </label>
              <label className="flex items-center gap-2">
                Output:
                <select
                  value={outputFormat}
                  onChange={(e) => setOutputFormat(e.target.value as 'wav' | 'mp3')}
                  className="rounded-lg border border-matte-border bg-white px-2 py-1"
                >
                  <option value="wav">WAV (PCM)</option>
                  <option value="mp3">MP3</option>
                </select>
              </label>
            </div>
            <Button size="sm" onClick={handleEnhance} isLoading={running} leftIcon={<Sparkles className="w-3.5 h-3.5" />}>
              Enhance Audio
            </Button>
          </GlassCard>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <GlassCard className="p-5 space-y-3">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-ink-900">Original Audio</span>
                <Badge tone="neutral">Preserved</Badge>
              </div>
              {beforeUrl && <audio controls src={beforeUrl} className="w-full" />}
              {result?.before && (
                <pre className="text-[11px] font-mono text-ink-600 bg-matte-surface p-3 rounded-xl overflow-x-auto">
                  {JSON.stringify(result.before, null, 2)}
                </pre>
              )}
            </GlassCard>

            <GlassCard className="p-5 space-y-3">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-ink-900">Enhanced Audio</span>
                {afterUrl && (
                  <a href={afterUrl} download className="text-accent-blue font-medium flex items-center gap-1 hover:underline">
                    <Download className="w-3.5 h-3.5" /> Download {outputFormat.toUpperCase()}
                  </a>
                )}
              </div>
              {afterUrl ? <audio controls src={afterUrl} className="w-full" /> : <p className="text-xs text-ink-500">Run enhancement to listen & verify.</p>}
              {result?.after && (
                <pre className="text-[11px] font-mono text-ink-600 bg-matte-surface p-3 rounded-xl overflow-x-auto">
                  {JSON.stringify(result.after, null, 2)}
                </pre>
              )}
            </GlassCard>
          </div>
        </>
      )}
    </div>
  );
};
