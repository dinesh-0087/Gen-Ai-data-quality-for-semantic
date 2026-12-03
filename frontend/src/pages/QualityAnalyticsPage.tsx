import React, { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  Legend,
  LineChart,
  Line,
} from 'recharts';
import { BarChart3, CheckCircle2, AlertTriangle, Database, Clock } from 'lucide-react';
import { dqApi } from '../lib/api';
import { useTheme } from '../contexts/ThemeContext';
import {
  Badge,
  CardBody,
  CardHeader,
  GlassCard,
  PageHeader,
  StatTile,
} from '../components/ui/DesignSystem';

const PIE_COLORS = ['#B4444C', '#A66E1E', '#7970A6', '#4A6B94'];

export const QualityAnalyticsPage: React.FC = () => {
  const { theme } = useTheme();
  const [data, setData] = useState<any>(null);
  const isDark = theme === 'dark';
  const gridColor = isDark ? '#2A354A' : '#E3DFD7';
  const tickColor = isDark ? '#94A3B8' : '#586274';
  const tooltipStyle = {
    backgroundColor: isDark ? 'rgba(19, 25, 38, 0.94)' : 'rgba(255, 255, 255, 0.95)',
    borderColor: isDark ? 'rgba(148, 163, 184, 0.2)' : '#E3DFD7',
    color: isDark ? '#EBF0F8' : '#1F242D',
    borderRadius: '0.75rem',
    fontSize: '12px',
  };

  useEffect(() => {
    dqApi.getAnalyticsSummary().then(setData);
  }, []);

  if (!data) {
    return <div className="p-8 text-xs text-ink-500">Loading real-time quality analytics...</div>;
  }

  const { kpis, charts } = data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Quality Analytics Dashboard"
        subtitle="Live database metrics across all assessed datasets, semantic triples, repair improvements, and multimedia pipelines."
      />

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
        <StatTile label="Uploaded Files" value={kpis.total_uploaded_files} icon={<Database className="w-4 h-4" />} accent="blue" />
        <StatTile label="Datasets Analysed" value={kpis.total_datasets_analysed} icon={<BarChart3 className="w-4 h-4" />} accent="lavender" />
        <StatTile label="Records / Triples" value={`${kpis.total_records} / ${kpis.total_triples}`} icon={<Database className="w-4 h-4" />} accent="blue" />
        <StatTile label="Overall Score" value={`${kpis.overall_quality_score}%`} icon={<CheckCircle2 className="w-4 h-4" />} accent="success" />
        <StatTile label="Critical / High" value={`${kpis.critical_issues} / ${kpis.high_priority_issues}`} icon={<AlertTriangle className="w-4 h-4" />} accent="danger" />
        <StatTile label="Avg Time (ms)" value={kpis.avg_processing_ms} hint={`${kpis.issues_resolved} issues resolved`} icon={<Clock className="w-4 h-4" />} accent="lavender" />
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
        <GlassCard className="p-4 flex justify-between items-center">
          <span className="text-ink-600">Successful Jobs</span>
          <Badge tone="success">{kpis.files_processed_successfully}</Badge>
        </GlassCard>
        <GlassCard className="p-4 flex justify-between items-center">
          <span className="text-ink-600">Awaiting Processing</span>
          <Badge tone="lavender">{kpis.files_awaiting_processing}</Badge>
        </GlassCard>
        <GlassCard className="p-4 flex justify-between items-center">
          <span className="text-ink-600">Processing Failures</span>
          <Badge tone={kpis.processing_failures > 0 ? 'danger' : 'neutral'}>{kpis.processing_failures}</Badge>
        </GlassCard>
        <GlassCard className="p-4 flex justify-between items-center">
          <span className="text-ink-600">Issues Resolved</span>
          <Badge tone="blue">{kpis.issues_resolved}</Badge>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard>
          <CardHeader>
            <h2 className="text-sm font-semibold text-ink-900">Quality by Dimension</h2>
          </CardHeader>
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.quality_by_dimension}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="dimension" tick={{ fontSize: 10, fill: tickColor }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: tickColor }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="average_score" fill={isDark ? '#6C99E6' : '#4A6B94'} radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </GlassCard>

        <GlassCard>
          <CardHeader>
            <h2 className="text-sm font-semibold text-ink-900">Issue Severity Distribution</h2>
          </CardHeader>
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={charts.issue_severity_distribution} dataKey="count" nameKey="severity" cx="50%" cy="50%" outerRadius={90} label>
                  {charts.issue_severity_distribution.map((_e: any, idx: number) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </CardBody>
        </GlassCard>

        <GlassCard>
          <CardHeader>
            <h2 className="text-sm font-semibold text-ink-900">Before vs After Repair Quality</h2>
          </CardHeader>
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.before_and_after}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="filename" tick={{ fontSize: 10, fill: tickColor }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: tickColor }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
                <Bar dataKey="before_score" name="Before" fill={isDark ? '#64748B' : '#959EAE'} radius={[6, 6, 0, 0]} />
                <Bar dataKey="after_score" name="After" fill={isDark ? '#4ACA87' : '#2E7D5B'} radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </GlassCard>

        <GlassCard>
          <CardHeader>
            <h2 className="text-sm font-semibold text-ink-900">Processing History Trend</h2>
          </CardHeader>
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={charts.processing_history}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: tickColor }} />
                <YAxis tick={{ fontSize: 11, fill: tickColor }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
                <Line type="monotone" dataKey="completed" stroke={isDark ? '#6C99E6' : '#4A6B94'} strokeWidth={2} />
                <Line type="monotone" dataKey="failed" stroke={isDark ? '#F06B76' : '#B4444C'} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </CardBody>
        </GlassCard>
      </div>
    </div>
  );
};
