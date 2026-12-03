import React, { useEffect, useState } from 'react';
import { FileSpreadsheet, Wand2, Download } from 'lucide-react';
import { dqApi, buildApiUrl } from '../lib/api';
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

export const DocumentDatasetCleaningPage: React.FC = () => {
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [cleaningId, setCleaningId] = useState<string | null>(null);
  const [resultsByDs, setResultsByDs] = useState<Record<string, any>>({});

  const load = async () => {
    const res = await dqApi.listDatasets();
    const eligible = (res.datasets || []).filter((d: DatasetItem) =>
      ['DOCUMENT', 'STRUCTURED', 'SEMANTIC'].includes(d.file_category)
    );
    setDatasets(eligible);
    const map: Record<string, any> = {};
    await Promise.all(
      eligible.slice(0, 15).map(async (d: DatasetItem) => {
        const rep = await dqApi.getRepairs(d.id);
        if (rep.repair_results?.length) map[d.id] = rep.repair_results[0];
      })
    );
    setResultsByDs(map);
  };

  useEffect(() => {
    load();
  }, []);

  const handleClean = async (id: string) => {
    setCleaningId(id);
    try {
      const res = await dqApi.runRepair(id);
      setResultsByDs((prev) => ({ ...prev, [id]: res.repair_result }));
      await load();
    } finally {
      setCleaningId(null);
    }
  };

  const handleDownload = async (resultId: string) => {
    const res = await dqApi.getRepairSignedUrl(resultId);
    window.open(buildApiUrl(res.download_url), '_blank', 'noopener,noreferrer');
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Document & Dataset Cleaning"
        subtitle="Dedicated cleaning pipelines for PDF/DOCX/TXT documents, CSV/Excel/JSON datasets, and RDF/TTL/OWL semantic graphs."
      />

      {datasets.length === 0 ? (
        <EmptyState
          icon={<FileSpreadsheet className="w-6 h-6" />}
          title="No documents, structured datasets, or semantic files uploaded"
          description="Upload CSV, Excel, JSON, PDF, DOCX, TXT, or RDF/TTL files to clean and download verified outputs."
        />
      ) : (
        <GlassCard>
          <CardHeader>
            <h2 className="text-sm font-semibold text-ink-900">Eligible Datasets & Documents ({datasets.length})</h2>
          </CardHeader>
          <CardBody className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="bg-matte-surface text-ink-600 border-b border-matte-border">
                <tr>
                  <th className="py-3 px-4 font-semibold">File</th>
                  <th className="py-3 px-4 font-semibold">Category</th>
                  <th className="py-3 px-4 font-semibold">Before → After Score</th>
                  <th className="py-3 px-4 font-semibold">Verification</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-matte-border/60">
                {datasets.map((ds) => {
                  const res = resultsByDs[ds.id];
                  return (
                    <tr key={ds.id}>
                      <td className="py-3 px-4 font-medium text-ink-900">{ds.original_filename}</td>
                      <td className="py-3 px-4">
                        <Badge tone="blue">{ds.file_category}</Badge>
                      </td>
                      <td className="py-3 px-4">
                        {res ? `${res.original_score}% → ${res.final_score}%` : 'Not cleaned yet'}
                      </td>
                      <td className="py-3 px-4">
                        {res ? (
                          <Badge tone={res.verification_status === 'PASSED' ? 'success' : 'warning'}>
                            {res.verification_status}
                          </Badge>
                        ) : (
                          <Badge tone="neutral">Pending</Badge>
                        )}
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex justify-end gap-2">
                          <Button
                            size="sm"
                            isLoading={cleaningId === ds.id}
                            onClick={() => handleClean(ds.id)}
                            leftIcon={<Wand2 className="w-3.5 h-3.5" />}
                          >
                            Clean & Verify
                          </Button>
                          {res && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => handleDownload(res.id)}
                              leftIcon={<Download className="w-3.5 h-3.5" />}
                            >
                              Download
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </CardBody>
        </GlassCard>
      )}
    </div>
  );
};
