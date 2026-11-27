import React, { useEffect, useState } from 'react';
import {
  TrendingUp,
  Clock,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Server,
  Activity,
  Layers,
  BarChart3,
  PieChart as PieIcon,
  Zap,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Cell,
  PieChart,
  Pie,
  Legend,
  AreaChart,
  Area,
} from 'recharts';
import { getRecoveryAnalytics } from '../services/api';
import { RecoveryAnalyticsResponse } from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';

export const Analytics: React.FC = () => {
  const { refreshKey } = useConnection();
  const [data, setData] = useState<RecoveryAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    getRecoveryAnalytics()
      .then((res) => {
        if (mounted) {
          setData(res);
          setError(null);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (mounted) {
          console.error('Failed to load recovery analytics', err);
          setError(err.response?.data?.detail || err.message || 'Failed to fetch analytics');
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, [refreshKey]);

  // Format metric distribution for Recharts
  const metricData = React.useMemo(() => {
    return (data?.metric_distribution || []).map((m) => ({
      name: m.metric.toUpperCase(),
      count: m.count,
    }));
  }, [data]);

  // Format container distribution for Recharts
  const containerData = React.useMemo(() => {
    return (data?.container_distribution || []).map((c) => ({
      name: c.container_name,
      incidents: c.incidents,
      recoveries: c.recoveries,
    }));
  }, [data]);

  // Format outcome distribution for Recharts
  const outcomeData = React.useMemo(() => {
    if (!data?.summary) return [];
    return [
      { name: 'SUCCEEDED', value: data.summary.successful_recoveries, color: '#10b981' },
      { name: 'FAILED', value: data.summary.failed_recoveries, color: '#ef4444' },
    ].filter((item) => item.value > 0);
  }, [data]);

  const formatSeconds = (sec: number | null | undefined): string => {
    if (sec === null || sec === undefined) return 'N/A';
    if (sec < 60) return `${Math.round(sec)}s`;
    const mins = Math.floor(sec / 60);
    const remSec = Math.round(sec % 60);
    return `${mins}m ${remSec}s`;
  };

  const summary = data?.summary;

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="p-5 rounded-2xl bg-gradient-to-r from-cyan-950/40 via-slate-900/60 to-slate-900/60 border border-cyan-500/30 flex items-start gap-4">
        <div className="p-2.5 rounded-xl bg-cyan-500/20 text-cyan-400 shrink-0 mt-0.5">
          <TrendingUp className="w-5 h-5" />
        </div>
        <div className="text-xs space-y-1">
          <div className="font-semibold text-white text-sm flex items-center gap-2">
            Database-Backed Recovery Analytics & MTTR Engine
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 uppercase">
              100% Authentic Telemetry
            </span>
          </div>
          <p className="text-slate-300 leading-relaxed font-sans">
            Metrics are computed dynamically from real incident logs, operator approval decisions, and Docker recovery verification outcomes. Zero fabricated or simulated stats are displayed.
          </p>
        </div>
      </div>

      {loading ? (
        <div className="p-16 flex flex-col items-center justify-center text-slate-400 font-mono text-xs gap-3">
          <Activity className="w-8 h-8 animate-spin text-cyan-400" />
          <span>Aggregating recovery performance records from SQLite audit stores...</span>
        </div>
      ) : error ? (
        <div className="p-8 rounded-2xl bg-rose-950/20 border border-rose-500/30 text-rose-300 font-mono text-xs">
          {error}
        </div>
      ) : !data || !data.has_data || !summary ? (
        <div className="p-12 rounded-2xl bg-slate-900/40 border border-slate-800 text-center space-y-3">
          <Clock className="w-8 h-8 text-amber-400 mx-auto" />
          <h3 className="text-sm font-semibold text-white">Insufficient Recovery Data</h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto font-mono">
            No resolved incidents or recoveries recorded yet in the database. Run a Demo Lab scenario or perform a recovery to generate live metrics.
          </p>
        </div>
      ) : (
        <>
          {/* Key Metric KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Incident MTTR */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-slate-400 uppercase tracking-wider">Incident MTTR</span>
                <Clock className="w-4 h-4 text-cyan-400" />
              </div>
              <div className="text-2xl font-bold font-mono text-white">
                {formatSeconds(summary.mean_time_to_recovery_seconds)}
              </div>
              <p className="text-[11px] text-slate-400 font-mono">
                Mean time from anomaly trigger to sustained resolution
              </p>
            </div>

            {/* Recovery Execution MTTR */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-slate-400 uppercase tracking-wider">Execution MTTR</span>
                <Zap className="w-4 h-4 text-amber-400" />
              </div>
              <div className="text-2xl font-bold font-mono text-amber-300">
                {formatSeconds(summary.mean_recovery_execution_seconds)}
              </div>
              <p className="text-[11px] text-slate-400 font-mono">
                Mean Docker action runtime + 3-sample health check
              </p>
            </div>

            {/* Recovery Success Rate */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-slate-400 uppercase tracking-wider">Success Rate</span>
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
              </div>
              <div className="text-2xl font-bold font-mono text-emerald-300">
                {summary.recovery_success_rate !== null ? `${summary.recovery_success_rate}%` : 'N/A'}
              </div>
              <p className="text-[11px] text-slate-400 font-mono">
                {summary.successful_recoveries} succeeded / {summary.total_recovery_attempts} total attempts
              </p>
            </div>

            {/* Approval Latency */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-slate-400 uppercase tracking-wider">Approval Latency</span>
                <Layers className="w-4 h-4 text-indigo-400" />
              </div>
              <div className="text-2xl font-bold font-mono text-indigo-300">
                {formatSeconds(summary.mean_approval_latency_seconds)}
              </div>
              <p className="text-[11px] text-slate-400 font-mono">
                Mean operator response time to incident gate
              </p>
            </div>
          </div>

          {/* Incident Resolution Breakdown Banner */}
          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 flex flex-wrap items-center justify-between gap-4 font-mono text-xs">
            <div className="flex items-center gap-6">
              <div>
                <span className="text-slate-400">Total Incidents: </span>
                <strong className="text-white">{summary.total_incidents}</strong>
              </div>
              <div>
                <span className="text-slate-400">Resolved: </span>
                <strong className="text-emerald-400">{summary.resolved_incidents}</strong>
              </div>
              <div>
                <span className="text-slate-400">Open / Active: </span>
                <strong className="text-amber-400">{summary.open_incidents}</strong>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-slate-400">Fleet Resolution Rate:</span>
              <Badge variant={summary.incident_resolution_rate >= 80 ? 'success' : summary.incident_resolution_rate >= 50 ? 'warning' : 'danger'}>
                {summary.incident_resolution_rate}%
              </Badge>
            </div>
          </div>

          {/* Charts Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Metric-Wise Distribution */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                    <BarChart3 className="w-4 h-4 text-cyan-400" />
                    Incidents by Anomaly Metric
                  </h3>
                  <p className="text-xs text-slate-400 font-mono">
                    Breakdown of threshold violations detected
                  </p>
                </div>
                <Badge variant="neutral">{metricData.length} METRICS</Badge>
              </div>

              {metricData.length > 0 ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={metricData} margin={{ top: 10, right: 10, left: -20, bottom: 20 }}>
                      <XAxis dataKey="name" stroke="#64748b" fontSize={11} fontFamily="monospace" />
                      <YAxis stroke="#64748b" fontSize={11} fontFamily="monospace" allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#0f172a',
                          borderColor: '#334155',
                          borderRadius: '0.75rem',
                          fontSize: '12px',
                          fontFamily: 'monospace',
                        }}
                      />
                      <Bar dataKey="count" fill="#06b6d4" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="py-12 text-center text-slate-500 font-mono text-xs">
                  No metric distribution data available.
                </div>
              )}
            </div>

            {/* Container-Wise Distribution */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                    <Server className="w-4 h-4 text-cyan-400" />
                    Incidents by Target Container
                  </h3>
                  <p className="text-xs text-slate-400 font-mono">
                    Per-container incident frequency across the fleet
                  </p>
                </div>
                <Badge variant="neutral">{containerData.length} CONTAINERS</Badge>
              </div>

              {containerData.length > 0 ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={containerData} margin={{ top: 10, right: 10, left: -20, bottom: 20 }}>
                      <XAxis dataKey="name" stroke="#64748b" fontSize={11} fontFamily="monospace" />
                      <YAxis stroke="#64748b" fontSize={11} fontFamily="monospace" allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#0f172a',
                          borderColor: '#334155',
                          borderRadius: '0.75rem',
                          fontSize: '12px',
                          fontFamily: 'monospace',
                        }}
                      />
                      <Bar dataKey="incidents" fill="#3b82f6" name="Incidents" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="py-12 text-center text-slate-500 font-mono text-xs">
                  No container distribution data available.
                </div>
              )}
            </div>
          </div>

          {/* Recovery Outcomes Summary */}
          {outcomeData.length > 0 && (
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                    <PieIcon className="w-4 h-4 text-emerald-400" />
                    Historical Recovery Outcome Distribution
                  </h3>
                  <p className="text-xs text-slate-400 font-mono">
                    Results of post-recovery multi-sample health verifications
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 font-mono">
                {outcomeData.map((outcome, idx) => (
                  <div
                    key={idx}
                    className="p-4 rounded-xl bg-slate-950/50 border border-slate-800 flex items-center justify-between"
                  >
                    <div className="flex items-center gap-2.5">
                      <div
                        className="w-3 h-3 rounded-full"
                        style={{ backgroundColor: outcome.color }}
                      />
                      <span className="text-xs text-slate-200">{outcome.name}</span>
                    </div>
                    <span className="text-sm font-bold text-white">{outcome.value}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
