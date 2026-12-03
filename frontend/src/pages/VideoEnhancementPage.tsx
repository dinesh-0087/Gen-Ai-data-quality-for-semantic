import React, { useEffect, useState } from 'react';
import { Film, Sparkles, Download } from 'lucide-react';
import { dqApi, buildApiUrl } from '../lib/api';
import { DatasetItem } from '../types';
import {
  Badge,
  Button,
  EmptyState,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const VideoEnhancementPage: React.FC = () => {
  const [videos, setVideos] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [denoise, setDenoise] = useState(true);
  const [audioDenoise, setAudioDenoise] = useState(true);
  const [targetRes, setTargetRes] = useState('original');
  const [targetFps, setTargetFps] = useState('original');
  const [preserveAspect, setPreserveAspect] = useState(true);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [beforeUrl, setBeforeUrl] = useState('');
  const [afterUrl, setAfterUrl] = useState('');

  useEffect(() => {
    dqApi.listDatasets('VIDEO').then((res) => {
      const list = res.datasets || [];
      setVideos(list);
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
          warnings: latest.verification_details?.warnings || [],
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
      const res = await dqApi.enhanceVideo(selectedId, {
        denoise,
        audio_denoise: audioDenoise,
        target_resolution: targetRes,
        target_fps: targetFps,
        preserve_aspect_ratio: preserveAspect,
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
        title="Video Enhancement Studio"
        subtitle="Temporal denoising, aspect-preserving upscaling, frame-rate interpolation, audio cleanup, and A/V sync verification."
        actions={
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs"
          >
            <option value="">Select video...</option>
            {videos.map((d) => (
              <option key={d.id} value={d.id}>
                {d.original_filename}
              </option>
            ))}
          </select>
        }
      />

      {videos.length === 0 ? (
        <EmptyState
          icon={<Film className="w-6 h-6" />}
          title="No videos uploaded yet"
          description="Upload MP4, MOV, AVI, or MKV videos in Universal Upload to denoise, interpolate, or upscale."
        />
      ) : (
        <>
          <GlassCard className="p-5 flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={denoise} onChange={(e) => setDenoise(e.target.checked)} />
                Video Denoise
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={audioDenoise} onChange={(e) => setAudioDenoise(e.target.checked)} />
                Audio Denoise
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={preserveAspect} onChange={(e) => setPreserveAspect(e.target.checked)} />
                Preserve Aspect Ratio
              </label>
              <label className="flex items-center gap-2">
                Resolution:
                <select value={targetRes} onChange={(e) => setTargetRes(e.target.value)} className="rounded-lg border border-matte-border bg-white px-2 py-1">
                  <option value="original">Original</option>
                  <option value="720p">720p HD</option>
                  <option value="1080p">1080p FHD</option>
                </select>
              </label>
              <label className="flex items-center gap-2">
                Frame Rate:
                <select value={targetFps} onChange={(e) => setTargetFps(e.target.value)} className="rounded-lg border border-matte-border bg-white px-2 py-1">
                  <option value="original">Original FPS</option>
                  <option value="30">30 FPS</option>
                  <option value="60">60 FPS</option>
                </select>
              </label>
            </div>
            <Button size="sm" onClick={handleEnhance} isLoading={running} leftIcon={<Sparkles className="w-3.5 h-3.5" />}>
              Enhance Video
            </Button>
          </GlassCard>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <GlassCard className="p-4 space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-ink-900">Original Video</span>
                <Badge tone="neutral">Preserved</Badge>
              </div>
              {beforeUrl && <video controls src={beforeUrl} className="w-full max-h-72 rounded-xl bg-ink-950/10" />}
              {result?.before && (
                <p className="text-[11px] text-ink-600">
                  {result.before.resolution} · {result.before.fps} fps · {result.before.duration_seconds}s
                </p>
              )}
            </GlassCard>

            <GlassCard className="p-4 space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-ink-900">Enhanced MP4 Output</span>
                {afterUrl && (
                  <a href={afterUrl} download className="text-accent-blue font-medium flex items-center gap-1 hover:underline">
                    <Download className="w-3.5 h-3.5" /> Download MP4
                  </a>
                )}
              </div>
              {afterUrl ? (
                <video controls src={afterUrl} className="w-full max-h-72 rounded-xl bg-ink-950/10" />
              ) : (
                <div className="h-56 flex items-center justify-center text-xs text-ink-500">Run enhancement to inspect output.</div>
              )}
              {result?.after && (
                <p className="text-[11px] text-ink-600">
                  {result.after.resolution} · {result.after.fps} fps · {result.after.duration_seconds}s
                </p>
              )}
              {result?.warnings?.length > 0 && (
                <p className="text-[11px] text-status-warning">{result.warnings.join(' ')}</p>
              )}
            </GlassCard>
          </div>
        </>
      )}
    </div>
  );
};
