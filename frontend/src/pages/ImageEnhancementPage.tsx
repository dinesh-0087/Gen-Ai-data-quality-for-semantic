import React, { useEffect, useState } from 'react';
import { Image as ImageIcon, Sparkles, Download } from 'lucide-react';
import { dqApi, buildApiUrl } from '../lib/api';
import { DatasetItem } from '../types';
import {
  Badge,
  Button,
  EmptyState,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const ImageEnhancementPage: React.FC = () => {
  const [images, setImages] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [denoise, setDenoise] = useState(true);
  const [sharpen, setSharpen] = useState(true);
  const [contrast, setContrast] = useState(true);
  const [upscale, setUpscale] = useState(2);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [beforeUrl, setBeforeUrl] = useState('');
  const [afterUrl, setAfterUrl] = useState('');

  useEffect(() => {
    dqApi.listDatasets('IMAGE').then((res) => {
      const list = res.datasets || [];
      setImages(list);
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
      const res = await dqApi.enhanceImage(selectedId, {
        denoise,
        sharpen,
        enhance_contrast: contrast,
        upscale_factor: upscale,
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
        title="Image Enhancement Studio"
        subtitle="Denoising, blur reduction, sharpening, CLAHE brightness/contrast restoration, and aspect-preserving upscaling."
        actions={
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-xs"
          >
            <option value="">Select image...</option>
            {images.map((d) => (
              <option key={d.id} value={d.id}>
                {d.original_filename}
              </option>
            ))}
          </select>
        }
      />

      {images.length === 0 ? (
        <EmptyState
          icon={<ImageIcon className="w-6 h-6" />}
          title="No images uploaded yet"
          description="Upload JPG, JPEG, PNG, or WEBP images in Universal Upload to enhance and compare."
        />
      ) : (
        <>
          <GlassCard className="p-5 flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={denoise} onChange={(e) => setDenoise(e.target.checked)} />
                NLM Denoise
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={sharpen} onChange={(e) => setSharpen(e.target.checked)} />
                Deblur & Sharpen
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={contrast} onChange={(e) => setContrast(e.target.checked)} />
                CLAHE Contrast & Brightness
              </label>
              <label className="flex items-center gap-2">
                Upscale:
                <select
                  value={upscale}
                  onChange={(e) => setUpscale(Number(e.target.value))}
                  className="rounded-lg border border-matte-border bg-white px-2 py-1"
                >
                  <option value={1}>1x (Original)</option>
                  <option value={2}>2x</option>
                  <option value={4}>4x</option>
                </select>
              </label>
            </div>
            <Button size="sm" onClick={handleEnhance} isLoading={running} leftIcon={<Sparkles className="w-3.5 h-3.5" />}>
              Enhance Image
            </Button>
          </GlassCard>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <GlassCard className="p-4 space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-ink-900">Original Image</span>
                <Badge tone="neutral">Preserved</Badge>
              </div>
              {beforeUrl && <img src={beforeUrl} alt="Original" className="w-full max-h-80 object-contain rounded-xl bg-matte-subtle/60" />}
              {result?.before && (
                <p className="text-[11px] text-ink-600">
                  {result.before.width}×{result.before.height} · Sharpness: {result.before.sharpness_laplacian_var} · Noise σ: {result.before.estimated_noise_sigma}
                </p>
              )}
            </GlassCard>

            <GlassCard className="p-4 space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-ink-900">Enhanced Output</span>
                {afterUrl && (
                  <a href={afterUrl} download className="text-accent-blue font-medium flex items-center gap-1 hover:underline">
                    <Download className="w-3.5 h-3.5" /> Download
                  </a>
                )}
              </div>
              {afterUrl ? (
                <img src={afterUrl} alt="Enhanced" className="w-full max-h-80 object-contain rounded-xl bg-matte-subtle/60" />
              ) : (
                <div className="h-60 flex items-center justify-center text-xs text-ink-500">Run enhancement to preview result.</div>
              )}
              {result?.after && (
                <p className="text-[11px] text-ink-600">
                  {result.after.width}×{result.after.height} · Sharpness: {result.after.sharpness_laplacian_var} · Noise σ: {result.after.estimated_noise_sigma}
                </p>
              )}
            </GlassCard>
          </div>
        </>
      )}
    </div>
  );
};
