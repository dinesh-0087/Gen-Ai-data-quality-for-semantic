import React, { useEffect, useMemo, useRef, useState } from 'react';
import cytoscape from 'cytoscape';
import { Share2, Search, ZoomIn, ZoomOut, Maximize2, Download, Play } from 'lucide-react';
import { dqApi, getToken, buildApiUrl } from '../lib/api';
import { DatasetItem } from '../types';
import { useTheme } from '../contexts/ThemeContext';
import {
  Badge,
  Button,
  CardBody,
  CardHeader,
  EmptyState,
  GlassCard,
  PageHeader,
} from '../components/ui/DesignSystem';

export const KnowledgeGraphPage: React.FC = () => {
  const { theme } = useTheme();
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [kgBundle, setKgBundle] = useState<{ graph: any; entities: any[]; relationships: any[] } | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [selectedNode, setSelectedNode] = useState<any | null>(null);
  const [building, setBuilding] = useState(false);

  useEffect(() => {
    dqApi.listDatasets().then((res) => {
      const list = res.datasets || [];
      setDatasets(list);
      if (list.length > 0) setSelectedId(list[0].id);
    });
  }, []);

  const loadGraph = async (id: string) => {
    if (!id) return;
    const res = await dqApi.getKnowledgeGraph(id);
    setKgBundle(res.graph ? res : null);
    setSelectedNode(null);
  };

  useEffect(() => {
    if (selectedId) loadGraph(selectedId);
  }, [selectedId]);

  const entityTypes = useMemo(() => {
    if (!kgBundle) return [];
    return Array.from(new Set(kgBundle.entities.map((e) => e.entity_type))).sort();
  }, [kgBundle]);

  const filteredEntities = useMemo(() => {
    if (!kgBundle) return [];
    return kgBundle.entities.filter((e) => {
      const matchType = typeFilter === 'ALL' || e.entity_type === typeFilter;
      const q = searchTerm.trim().toLowerCase();
      const matchSearch = !q || e.label.toLowerCase().includes(q) || e.uri.toLowerCase().includes(q);
      return matchType && matchSearch;
    });
  }, [kgBundle, typeFilter, searchTerm]);

  useEffect(() => {
    if (!containerRef.current || !kgBundle) return;
    const visibleIds = new Set(filteredEntities.map((e) => e.id));
    const elements: cytoscape.ElementDefinition[] = [
      ...filteredEntities.map((e) => ({
        data: {
          id: e.id,
          label: e.label,
          entity_type: e.entity_type,
          is_ai: e.is_ai_generated ? 'yes' : 'no',
          status: e.validation_status,
          raw: e,
        },
      })),
      ...kgBundle.relationships
        .filter((r) => visibleIds.has(r.source_entity_id) && visibleIds.has(r.target_entity_id))
        .map((r) => ({
          data: {
            id: r.id,
            source: r.source_entity_id,
            target: r.target_entity_id,
            label: r.predicate_label,
            is_ai: r.is_ai_generated ? 'yes' : 'no',
            status: r.validation_status,
            raw: r,
          },
        })),
    ];

    const isDark = theme === 'dark';
    const cy = cytoscape({
      container: containerRef.current,
      elements,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'font-size': '10px',
            color: isDark ? '#E2E8F0' : '#1f242d',
            'text-valign': 'bottom',
            'text-margin-y': 4,
            'background-color': isDark ? '#6C99E6' : '#4A6B94',
            width: 28,
            height: 28,
            'border-width': 2,
            'border-color': isDark ? '#131924' : '#ffffff',
          },
        },
        {
          selector: 'node[is_ai = "yes"]',
          style: {
            'background-color': isDark ? '#9E94D6' : '#7970A6',
            'border-style': 'dashed',
            'border-color': isDark ? '#CBD5E1' : '#414A5A',
          },
        },
        {
          selector: 'node[status = "DUPLICATE_CANDIDATE"]',
          style: { 'background-color': isDark ? '#F0B444' : '#A66E1E' },
        },
        {
          selector: 'edge',
          style: {
            width: 1.5,
            'line-color': isDark ? '#64748B' : '#959EAE',
            'target-arrow-color': isDark ? '#64748B' : '#959EAE',
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
            label: 'data(label)',
            'font-size': '9px',
            color: isDark ? '#94A3B8' : '#586274',
          },
        },
        {
          selector: 'edge[is_ai = "yes"]',
          style: {
            'line-style': 'dashed',
            'line-color': '#7970A6',
            'target-arrow-color': '#7970A6',
          },
        },
        {
          selector: 'edge[status = "CONFLICTING"]',
          style: {
            'line-color': '#B4444C',
            'target-arrow-color': '#B4444C',
            width: 2.5,
          },
        },
      ],
      layout: { name: 'cose', animate: false, padding: 30 },
    });

    cy.on('tap', 'node', (evt) => {
      setSelectedNode(evt.target.data('raw'));
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [kgBundle, filteredEntities, theme]);

  const handleBuild = async () => {
    if (!selectedId) return;
    setBuilding(true);
    try {
      const res = await dqApi.buildKnowledgeGraph(selectedId);
      setKgBundle(res);
    } finally {
      setBuilding(false);
    }
  };

  const handleDownloadTurtle = async () => {
    if (!selectedId) return;
    const token = getToken();
    const res = await fetch(buildApiUrl(`/api/knowledge-graph/${selectedId}/turtle`), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `knowledge_graph_${selectedId.slice(0, 8)}.ttl`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const incoming = useMemo(() => {
    if (!selectedNode || !kgBundle) return [];
    return kgBundle.relationships.filter((r) => r.target_entity_id === selectedNode.id);
  }, [selectedNode, kgBundle]);

  const outgoing = useMemo(() => {
    if (!selectedNode || !kgBundle) return [];
    return kgBundle.relationships.filter((r) => r.source_entity_id === selectedNode.id);
  }, [selectedNode, kgBundle]);

  const entityMap = useMemo(() => {
    const m: Record<string, any> = {};
    kgBundle?.entities.forEach((e) => {
      m[e.id] = e;
    });
    return m;
  }, [kgBundle]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Interactive Knowledge Graph"
        subtitle="RDF triple construction, entity/relationship extraction, provenance tracking, duplicate & conflict detection."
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
            <Button
              size="sm"
              onClick={handleBuild}
              isLoading={building}
              disabled={!selectedId}
              leftIcon={<Play className="w-3.5 h-3.5" />}
            >
              Construct Graph
            </Button>
            {kgBundle && (
              <Button size="sm" variant="outline" onClick={handleDownloadTurtle} leftIcon={<Download className="w-3.5 h-3.5" />}>
                Export Turtle
              </Button>
            )}
          </div>
        }
      />

      {!kgBundle ? (
        <EmptyState
          icon={<Share2 className="w-6 h-6" />}
          title="No Knowledge Graph generated yet"
          description="Click Construct Graph to extract entities, relationships, provenance evidence, and structural quality metrics."
        />
      ) : (
        <div className="space-y-6">
          {/* Graph Quality Report */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <GlassCard className="p-3.5">
              <p className="text-[11px] text-ink-500 uppercase">RDF Triples</p>
              <p className="text-lg font-semibold text-ink-900">{kgBundle.graph.triple_count}</p>
            </GlassCard>
            <GlassCard className="p-3.5">
              <p className="text-[11px] text-ink-500 uppercase">Entities</p>
              <p className="text-lg font-semibold text-ink-900">{kgBundle.graph.entity_count}</p>
            </GlassCard>
            <GlassCard className="p-3.5">
              <p className="text-[11px] text-ink-500 uppercase">Relationships</p>
              <p className="text-lg font-semibold text-ink-900">{kgBundle.graph.relationship_count}</p>
            </GlassCard>
            <GlassCard className="p-3.5">
              <p className="text-[11px] text-ink-500 uppercase">Duplicate Entities</p>
              <p className="text-lg font-semibold text-status-warning">{kgBundle.graph.duplicate_entities_detected}</p>
            </GlassCard>
            <GlassCard className="p-3.5">
              <p className="text-[11px] text-ink-500 uppercase">Isolated Nodes</p>
              <p className="text-lg font-semibold text-accent-lavender">{kgBundle.graph.missing_relationships_detected}</p>
            </GlassCard>
            <GlassCard className="p-3.5">
              <p className="text-[11px] text-ink-500 uppercase">Conflicts</p>
              <p className="text-lg font-semibold text-status-danger">{kgBundle.graph.conflicting_relationships_detected}</p>
            </GlassCard>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <GlassCard className="lg:col-span-2 overflow-hidden">
              <CardHeader className="flex-wrap">
                <div className="flex items-center gap-2 flex-1 min-w-[200px]">
                  <div className="relative flex-1">
                    <Search className="w-3.5 h-3.5 text-ink-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      value={searchTerm}
                      onChange={(e) => setSearchTerm(e.target.value)}
                      placeholder="Search entities..."
                      className="w-full rounded-xl border border-matte-border bg-white pl-8 pr-3 py-1.5 text-xs"
                    />
                  </div>
                  <select
                    value={typeFilter}
                    onChange={(e) => setTypeFilter(e.target.value)}
                    className="rounded-xl border border-matte-border bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value="ALL">All Entity Types</option>
                    {entityTypes.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 1.2)}
                    title="Zoom In"
                  >
                    <ZoomIn className="w-4 h-4" />
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 0.8)}
                    title="Zoom Out"
                  >
                    <ZoomOut className="w-4 h-4" />
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => cyRef.current?.fit()} title="Fit Graph">
                    <Maximize2 className="w-4 h-4" />
                  </Button>
                </div>
              </CardHeader>

              <div className="px-4 py-2 bg-matte-surface/70 border-b border-matte-border/60 flex flex-wrap gap-3 text-[11px] text-ink-600">
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-accent-blue inline-block" /> Source-verified entity
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-accent-lavender inline-block" /> AI-extracted (unverified)
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-status-warning inline-block" /> Duplicate candidate
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-0.5 bg-status-danger inline-block" /> Conflicting edge
                </span>
              </div>

              <div ref={containerRef} className="w-full h-[460px] bg-white/40" />
            </GlassCard>

            <GlassCard>
              <CardHeader>
                <h3 className="text-sm font-semibold text-ink-900">Entity Inspector</h3>
              </CardHeader>
              <CardBody className="space-y-4 text-xs">
                {!selectedNode ? (
                  <p className="text-ink-500">Click any node in the graph to inspect properties, incoming/outgoing relationships, provenance evidence, and validation status.</p>
                ) : (
                  <>
                    <div>
                      <p className="text-sm font-semibold text-ink-900">{selectedNode.label}</p>
                      <p className="font-mono text-[11px] text-ink-500 break-all mt-0.5">{selectedNode.uri}</p>
                      <div className="flex flex-wrap gap-1.5 mt-2">
                        <Badge tone="blue">{selectedNode.entity_type}</Badge>
                        <Badge tone={selectedNode.is_ai_generated ? 'lavender' : 'success'}>
                          {selectedNode.validation_status}
                        </Badge>
                        {selectedNode.ai_confidence != null && (
                          <Badge tone="neutral">Confidence: {Math.round(selectedNode.ai_confidence * 100)}%</Badge>
                        )}
                      </div>
                    </div>

                    <div className="p-3 rounded-xl bg-matte-surface border border-matte-border/70 space-y-1">
                      <p className="font-semibold text-ink-800">Provenance Evidence</p>
                      <p className="text-ink-600">Source: {selectedNode.provenance_source}</p>
                      <p className="text-ink-600">{selectedNode.provenance_evidence}</p>
                    </div>

                    {Object.keys(selectedNode.properties || {}).length > 0 && (
                      <div>
                        <p className="font-semibold text-ink-800 mb-1">Literal Properties</p>
                        <div className="space-y-1">
                          {Object.entries(selectedNode.properties).map(([k, v]) => (
                            <div key={k} className="flex justify-between gap-2 bg-white/70 px-2.5 py-1.5 rounded-lg border border-matte-border/50">
                              <span className="text-ink-500">{k}</span>
                              <span className="font-medium text-ink-900 truncate">{String(v)}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    <div>
                      <p className="font-semibold text-ink-800 mb-1">Outgoing Relationships ({outgoing.length})</p>
                      <div className="space-y-1 max-h-28 overflow-y-auto">
                        {outgoing.map((r) => (
                          <div key={r.id} className="p-2 rounded-lg bg-white/70 border border-matte-border/50">
                            <span className="font-medium text-accent-blue">{r.predicate_label}</span> →{' '}
                            <span>{entityMap[r.target_entity_id]?.label || r.target_entity_id}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <p className="font-semibold text-ink-800 mb-1">Incoming Relationships ({incoming.length})</p>
                      <div className="space-y-1 max-h-28 overflow-y-auto">
                        {incoming.map((r) => (
                          <div key={r.id} className="p-2 rounded-lg bg-white/70 border border-matte-border/50">
                            <span>{entityMap[r.source_entity_id]?.label || r.source_entity_id}</span> →{' '}
                            <span className="font-medium text-accent-lavender">{r.predicate_label}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                )}
              </CardBody>
            </GlassCard>
          </div>
        </div>
      )}
    </div>
  );
};
