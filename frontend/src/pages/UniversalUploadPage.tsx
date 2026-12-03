import React, { useEffect, useRef, useState } from 'react';
import {
  UploadCloud,
  FileCheck2,
  AlertCircle,
  Trash2,
  Download,
  GitBranch,
  Eye,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { dqApi, buildApiUrl, uploadFilesWithProgress } from '../lib/api';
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

export const UniversalUploadPage: React.FC = () => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [supportedFormats, setSupportedFormats] = useState<Record<string, string[]>>({});
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; text: string; rejected?: any[] } | null>(null);
  const [previewDataset, setPreviewDataset] = useState<DatasetItem | null>(null);
  const [mappingTarget, setMappingTarget] = useState<DatasetItem | null>(null);
  const [entityClass, setEntityClass] = useState('Record');
  const [subjectCol, setSubjectCol] = useState('');
  const [baseUri, setBaseUri] = useState('http://semanticdq.org/resource/');
  const [converting, setConverting] = useState(false);

  const loadData = async () => {
    const [fmtRes, dsRes] = await Promise.all([dqApi.supportedFormats(), dqApi.listDatasets()]);
    setSupportedFormats(fmtRes.formats || {});
    setDatasets(dsRes.datasets || []);
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleFilesAdded = (fileList: FileList | null) => {
    if (!fileList) return;
    setSelectedFiles((prev) => [...prev, ...Array.from(fileList)]);
    setFeedback(null);
  };

  const handleUpload = async () => {
    if (selectedFiles.length === 0) return;
    setUploading(true);
    setProgress(0);
    setFeedback(null);
    try {
      const res = await uploadFilesWithProgress(selectedFiles, setProgress);
      const okCount = res.uploaded?.length || 0;
      const badList = res.rejected || [];
      setSelectedFiles([]);
      await loadData();
      if (okCount > 0) {
        setPreviewDataset(res.uploaded[0].dataset);
      }
      setFeedback({
        type: badList.length > 0 && okCount === 0 ? 'error' : 'success',
        text: `Uploaded and profiled ${okCount} file(s).${badList.length ? ` Rejected ${badList.length} file(s).` : ''}`,
        rejected: badList,
      });
    } catch (err: any) {
      setFeedback({ type: 'error', text: err.message || 'Upload failed.' });
    } finally {
      setUploading(false);
    }
  };

  const handleDownloadOriginal = async (ds: DatasetItem) => {
    const res = await dqApi.getOriginalSignedUrl(ds.id);
    window.open(buildApiUrl(res.download_url), '_blank', 'noopener,noreferrer');
  };

  const handleDelete = async (id: string) => {
    await dqApi.deleteDataset(id);
    if (previewDataset?.id === id) setPreviewDataset(null);
    await loadData();
  };

  const handleConvertSemantic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mappingTarget) return;
    setConverting(true);
    try {
      const res = await dqApi.convertToSemantic(mappingTarget.id, {
        base_uri: baseUri,
        entity_class: entityClass,
        subject_column: subjectCol || null,
      });
      setMappingTarget(null);
      setFeedback({
        type: 'success',
        text: `Converted structured dataset into ${res.summary?.triples_generated ?? 0} RDF triples (${res.semantic_dataset?.original_filename}).`,
      });
      await loadData();
    } catch (err: any) {
      setFeedback({ type: 'error', text: err.message || 'Semantic conversion failed.' });
    } finally {
      setConverting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Universal Multimodal Upload"
        subtitle="Strict magic-byte validation, safe filename sanitization, private storage preservation, and automatic metadata profiling."
      />

      {/* Supported Formats Strip */}
      <GlassCard className="p-4">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
          {Object.entries(supportedFormats).map(([cat, exts]) => (
            <div key={cat} className="p-2.5 rounded-xl bg-matte-surface border border-matte-border/70">
              <p className="font-semibold text-ink-800 text-[11px] uppercase tracking-wide">{cat}</p>
              <p className="text-ink-500 mt-1 leading-relaxed">{exts.join(', ')}</p>
            </div>
          ))}
        </div>
      </GlassCard>

      {/* Drag & Drop Zone */}
      <GlassCard className="p-6">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            handleFilesAdded(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition-colors ${
            dragging
              ? 'border-accent-blue bg-accent-blue-soft/40'
              : 'border-matte-border bg-matte-surface/60 hover:border-accent-blue/60'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => handleFilesAdded(e.target.files)}
          />
          <UploadCloud className="w-10 h-10 text-accent-blue mx-auto mb-3" />
          <p className="text-sm font-semibold text-ink-900">
            Drag and drop files here, or click to browse
          </p>
          <p className="text-xs text-ink-500 mt-1">
            Supports multiple files across Documents, CSV/Excel/JSON, RDF/TTL/OWL, Images, Audio, and Video. Extension spoofing and embedded macros are rejected.
          </p>
        </div>

        {selectedFiles.length > 0 && (
          <div className="mt-4 space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-ink-800">{selectedFiles.length} file(s) staged</p>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" onClick={() => setSelectedFiles([])} disabled={uploading}>
                  Clear
                </Button>
                <Button size="sm" onClick={handleUpload} isLoading={uploading}>
                  Validate, Upload & Profile
                </Button>
              </div>
            </div>

            {uploading && (
              <div className="w-full bg-matte-subtle rounded-full h-2 overflow-hidden">
                <div className="bg-accent-blue h-2 transition-all" style={{ width: `${progress}%` }} />
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {selectedFiles.map((f, idx) => (
                <div
                  key={`${f.name}-${idx}`}
                  className="flex items-center justify-between px-3 py-2 rounded-xl bg-white/80 border border-matte-border text-xs"
                >
                  <span className="truncate font-medium text-ink-800">{f.name}</span>
                  <span className="text-ink-500 shrink-0 ml-2">{formatBytes(f.size)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {feedback && (
          <div
            className={`mt-4 p-3.5 rounded-xl border text-xs space-y-1 ${
              feedback.type === 'success'
                ? 'bg-status-success-soft border-status-success/20 text-status-success'
                : 'bg-status-danger-soft border-status-danger/20 text-status-danger'
            }`}
          >
            <div className="flex items-center gap-2 font-semibold">
              {feedback.type === 'success' ? <FileCheck2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
              <span>{feedback.text}</span>
            </div>
            {feedback.rejected && feedback.rejected.length > 0 && (
              <ul className="list-disc list-inside pl-1 text-status-danger">
                {feedback.rejected.map((r, i) => (
                  <li key={i}>
                    <strong>{r.filename}</strong>: {r.error}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </GlassCard>

      {/* Preview Panel */}
      {previewDataset && (
        <GlassCard>
          <CardHeader>
            <div>
              <h2 className="text-sm font-semibold text-ink-900">Dataset Preview: {previewDataset.original_filename}</h2>
              <p className="text-xs text-ink-500">
                SHA-256: <code className="font-mono">{previewDataset.sha256_hash.slice(0, 16)}...</code>
              </p>
            </div>
            <Button size="sm" variant="ghost" onClick={() => setPreviewDataset(null)}>
              Close Preview
            </Button>
          </CardHeader>
          <CardBody>
            <pre className="text-xs font-mono bg-matte-surface p-4 rounded-xl border border-matte-border overflow-x-auto max-h-64 text-ink-800">
              {JSON.stringify(previewDataset.preview, null, 2)}
            </pre>
          </CardBody>
        </GlassCard>
      )}

      {/* Semantic Mapping Modal */}
      {mappingTarget && (
        <GlassCard className="p-6 border-accent-lavender/40">
          <h3 className="text-sm font-semibold text-ink-900 mb-1">
            Semantic Mapping & RDF Conversion — {mappingTarget.original_filename}
          </h3>
          <p className="text-xs text-ink-500 mb-4">
            Structured CSV/Excel/JSON files are never automatically treated as semantic data. Specify explicit ontology class and subject mapping to generate a separate RDF Turtle dataset.
          </p>
          <form onSubmit={handleConvertSemantic} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-ink-700 mb-1">Base URI</label>
              <input
                value={baseUri}
                onChange={(e) => setBaseUri(e.target.value)}
                className="w-full rounded-xl border border-matte-border bg-white px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-ink-700 mb-1">Entity Class</label>
              <input
                value={entityClass}
                onChange={(e) => setEntityClass(e.target.value)}
                className="w-full rounded-xl border border-matte-border bg-white px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-ink-700 mb-1">Subject Column (optional)</label>
              <input
                value={subjectCol}
                onChange={(e) => setSubjectCol(e.target.value)}
                placeholder="e.g. id"
                className="w-full rounded-xl border border-matte-border bg-white px-3 py-2 text-xs"
              />
            </div>
            <div className="sm:col-span-3 flex justify-end gap-2 mt-2">
              <Button type="button" size="sm" variant="outline" onClick={() => setMappingTarget(null)}>
                Cancel
              </Button>
              <Button type="submit" size="sm" variant="lavender" isLoading={converting}>
                Generate RDF Turtle Dataset
              </Button>
            </div>
          </form>
        </GlassCard>
      )}

      {/* Upload History Table */}
      <GlassCard>
        <CardHeader>
          <h2 className="text-sm font-semibold text-ink-900">Upload History & Original File Vault</h2>
          <Badge tone="blue">{datasets.length} files</Badge>
        </CardHeader>
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="bg-matte-surface/80 text-ink-600 border-b border-matte-border">
              <tr>
                <th className="py-3 px-4 font-semibold">Filename</th>
                <th className="py-3 px-4 font-semibold">Category</th>
                <th className="py-3 px-4 font-semibold">Size</th>
                <th className="py-3 px-4 font-semibold">Status</th>
                <th className="py-3 px-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-matte-border/60">
              {datasets.map((ds) => (
                <tr key={ds.id} className="hover:bg-white/60">
                  <td className="py-3 px-4 font-medium text-ink-900">{ds.original_filename}</td>
                  <td className="py-3 px-4">
                    <Badge tone="blue">
                      {ds.file_category} ({ds.file_format.toUpperCase()})
                    </Badge>
                  </td>
                  <td className="py-3 px-4 text-ink-600">{formatBytes(ds.file_size_bytes)}</td>
                  <td className="py-3 px-4">
                    <Badge tone="lavender">{ds.status}</Badge>
                  </td>
                  <td className="py-3 px-4">
                    <div className="flex justify-end gap-1.5">
                      <Button size="sm" variant="ghost" onClick={() => setPreviewDataset(ds)} title="Preview">
                        <Eye className="w-3.5 h-3.5" />
                      </Button>
                      <Link to={`/profiling?dataset=${ds.id}`}>
                        <Button size="sm" variant="outline">
                          Profile
                        </Button>
                      </Link>
                      {ds.file_category === 'STRUCTURED' && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setMappingTarget(ds)}
                          leftIcon={<GitBranch className="w-3.5 h-3.5 text-accent-lavender" />}
                        >
                          Map RDF
                        </Button>
                      )}
                      <Button size="sm" variant="ghost" onClick={() => handleDownloadOriginal(ds)} title="Signed Download">
                        <Download className="w-3.5 h-3.5" />
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => handleDelete(ds.id)} title="Delete">
                        <Trash2 className="w-3.5 h-3.5 text-status-danger" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
              {datasets.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-ink-500">
                    No files uploaded yet.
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
