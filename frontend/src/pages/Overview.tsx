import React, { useEffect, useState, useMemo } from 'react';
import { Link } from 'react-router-dom';
import {
  Server,
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldAlert,
  ArrowUpRight,
  TrendingUp,
  Cpu,
  HardDrive,
  Layers,
  ArrowRight,
  AlertCircle,
} from 'lucide-react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';
import {
  getInfrastructureSummary,
  getTelemetrySnapshot,
  getIncidents,
  getApprovals,
  getRecoveryResults,
  getAuditEvents,
  getContainers,
} from '../services/api';
import {
  InfrastructureSummary,
  TelemetryMetric,
  Incident,
  ApprovalRequest,
  RecoveryResult,
  AuditEvent,
  Container,
} from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';

export const Overview: React.FC = () => {
  const { refreshKey } = useConnection();
  const [summary, setSummary] = useState<InfrastructureSummary>({ total: 0, running: 0, not_running: 0 });
  const [telemetry, setTelemetry] = useState<TelemetryMetric[]>([]);
  const [containers, setContainers] = useState<Container[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [recoveryResults, setRecoveryResults] = useState<RecoveryResult[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    let mounted = true;
    const fetchOverviewData = async () => {
      try {
        const [sumRes, contRes, telemRes, incRes, appRes, recRes, audRes] = await Promise.all([
          getInfrastructureSummary().catch(() => ({ total: 0, running: 0, not_running: 0 })),
          getContainers().catch(() => ({ total: 0, containers: [] })),
          getTelemetrySnapshot().catch(() => ({ total: 0, successful: 0, failed: 0, telemetry: [] })),
          getIncidents({ limit: 20 }).catch(() => ({ count: 0, incidents: [] })),
          getApprovals('all', 20).catch(() => ({ count: 0, approvals: [] })),
          getRecoveryResults({ limit: 20 }).catch(() => ({ total: 0, count: 0, offset: 0, limit: 20, results: [] })),
          getAuditEvents({ limit: 10 }).catch(() => ({ total: 0, count: 0, offset: 0, limit: 10, events: [] })),
        ]);

        if (mounted) {
          setSummary(sumRes);
          setContainers(contRes.containers || []);
          setTelemetry(telemRes.telemetry || []);
          setIncidents(incRes.incidents || []);
          setApprovals(appRes.approvals || []);
          setRecoveryResults(recRes.results || []);
          setAuditEvents(audRes.events || []);
          setLoading(false);
        }
      } catch (err) {
        console.error('Failed to load overview data', err);
        if (mounted) setLoading(false);
      }
    };

    fetchOverviewData();
  }, [refreshKey]);

  // Computed metrics
  const openIncidents = useMemo(() => incidents.filter((i) => i.status === 'open'), [incidents]);
  const criticalIncidents = useMemo(() => openIncidents.filter((i) => i.severity === 'critical'), [openIncidents]);
  const pendingApprovals = useMemo(() => approvals.filter((a) => a.status === 'pending'), [approvals]);
  const approvedReady = useMemo(() => approvals.filter((a) => a.status === 'approved'), [approvals]);
  const successfulRecoveries = useMemo(
    () => recoveryResults.filter((r) => r.status === 'succeeded').length,
    [recoveryResults]
  );
  const totalRecoveryAttempts = recoveryResults.length;
  const recoverySuccessRate =
    totalRecoveryAttempts > 0 ? `${Math.round((successfulRecoveries / totalRecoveryAttempts) * 100)}%` : 'N/A';

  // Chart data for telemetry snapshot
  const chartData = useMemo(() => {
    return telemetry.map((t) => ({
      name: t.container_name.length > 15 ? t.container_name.substring(0, 15) + '…' : t.container_name,
      cpu: Number(t.cpu_percent.toFixed(2)),
      memory: Number(t.memory_percent.toFixed(2)),
    }));
  }, [telemetry]);

  return (
    <div className="space-y-6">
      {/* Pending Approvals Urgent Banner */}
      {(pendingApprovals.length > 0 || approvedReady.length > 0) && (
        <div className="p-4 rounded-xl bg-gradient-to-r from-amber-500/10 via-amber-500/5 to-transparent border border-amber-500/30 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-amber-500/20 text-amber-400">
              <ShieldAlert className="w-5 h-5 animate-pulse" />
            </div>
            <div>
              <div className="text-sm font-semibold text-amber-200">
                Action Required in Recovery Center
              </div>
              <div className="text-xs text-amber-400/80">
                {pendingApprovals.length > 0 && `${pendingApprovals.length} recovery request(s) awaiting your decision.`}
                {pendingApprovals.length > 0 && approvedReady.length > 0 && ' • '}
                {approvedReady.length > 0 && `${approvedReady.length} approved recovery ready for safe execution.`}
              </div>
            </div>
          </div>
          <Link
            to="/recovery-center"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/40 text-xs font-medium transition-all"
          >
            Open Recovery Center
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      )}

      {/* KPI Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Total & Running Containers */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 hover:border-slate-700/80 transition-all shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono font-medium text-slate-400 uppercase tracking-wider">
              Fleet Containers
            </span>
            <div className="p-2 rounded-xl bg-cyan-500/10 text-cyan-400">
              <Server className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold font-mono text-white">{summary.total}</span>
            <span className="text-xs text-emerald-400 font-mono flex items-center">
              {summary.running} running
            </span>
          </div>
          <div className="mt-2 text-xs text-slate-400 flex items-center justify-between">
            <span>Stopped / Exited:</span>
            <span className="font-mono text-slate-300">{summary.not_running}</span>
          </div>
        </div>

        {/* Active Incidents */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 hover:border-slate-700/80 transition-all shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono font-medium text-slate-400 uppercase tracking-wider">
              Open Incidents
            </span>
            <div className={`p-2 rounded-xl ${openIncidents.length > 0 ? 'bg-rose-500/10 text-rose-400' : 'bg-emerald-500/10 text-emerald-400'}`}>
              <AlertTriangle className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className={`text-3xl font-bold font-mono ${openIncidents.length > 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
              {openIncidents.length}
            </span>
            {criticalIncidents.length > 0 && (
              <span className="text-xs text-rose-400 font-mono px-1.5 py-0.5 rounded bg-rose-500/20 border border-rose-500/30">
                {criticalIncidents.length} Critical
              </span>
            )}
          </div>
          <div className="mt-2 text-xs text-slate-400 flex items-center justify-between">
            <span>Historical Total:</span>
            <span className="font-mono text-slate-300">{incidents.length}</span>
          </div>
        </div>

        {/* Pending Approvals */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 hover:border-slate-700/80 transition-all shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono font-medium text-slate-400 uppercase tracking-wider">
              Pending Approvals
            </span>
            <div className="p-2 rounded-xl bg-amber-500/10 text-amber-400">
              <ShieldAlert className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className={`text-3xl font-bold font-mono ${pendingApprovals.length > 0 ? 'text-amber-400' : 'text-white'}`}>
              {pendingApprovals.length}
            </span>
            <span className="text-xs text-slate-400 font-mono">
              awaiting gate
            </span>
          </div>
          <div className="mt-2 text-xs text-slate-400 flex items-center justify-between">
            <span>Ready to execute:</span>
            <span className="font-mono text-cyan-400">{approvedReady.length}</span>
          </div>
        </div>

        {/* Recovery Success Rate */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 hover:border-slate-700/80 transition-all shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono font-medium text-slate-400 uppercase tracking-wider">
              Recovery Health
            </span>
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400">
              <CheckCircle2 className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold font-mono text-emerald-400">
              {recoverySuccessRate}
            </span>
            <span className="text-xs text-slate-400 font-mono">
              success rate
            </span>
          </div>
          <div className="mt-2 text-xs text-slate-400 flex items-center justify-between">
            <span>Total executions:</span>
            <span className="font-mono text-slate-300">{totalRecoveryAttempts}</span>
          </div>
        </div>
      </div>

      {/* Charts & Fleet Snapshot Section */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Telemetry Chart */}
        <div className="lg:col-span-2 p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-400" />
                Live Utilization Snapshot
              </h2>
              <p className="text-xs text-slate-400 font-mono">
                CPU and Memory usage percentage across active monitored containers
              </p>
            </div>
            <div className="flex items-center gap-3 text-xs font-mono">
              <span className="flex items-center gap-1.5 text-cyan-400">
                <span className="w-2.5 h-2.5 rounded-full bg-cyan-400" /> CPU %
              </span>
              <span className="flex items-center gap-1.5 text-purple-400">
                <span className="w-2.5 h-2.5 rounded-full bg-purple-400" /> Memory %
              </span>
            </div>
          </div>

          <div className="h-64 w-full">
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="cpuGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#06b6d4" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="memGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#a855f7" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#a855f7" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <YAxis stroke="#64748b" domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '0.75rem',
                      color: '#f8fafc',
                      fontSize: '12px',
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="cpu"
                    name="CPU %"
                    stroke="#06b6d4"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#cpuGrad)"
                  />
                  <Area
                    type="monotone"
                    dataKey="memory"
                    name="Memory %"
                    stroke="#a855f7"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#memGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-slate-500 text-xs font-mono">
                No active container telemetry available
              </div>
            )}
          </div>
        </div>

        {/* Fleet Quick Status Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Layers className="w-4 h-4 text-cyan-400" />
              Monitored Fleet
            </h2>
            <Link
              to="/infrastructure"
              className="text-xs text-cyan-400 hover:text-cyan-300 font-mono flex items-center gap-1"
            >
              All containers <ArrowUpRight className="w-3 h-3" />
            </Link>
          </div>

          <div className="flex-1 space-y-2.5 overflow-y-auto max-h-64 pr-1">
            {containers.map((cont) => {
              const metric = telemetry.find((t) => t.container_name === cont.name || t.container_id === cont.id);
              return (
                <div
                  key={cont.id}
                  className="p-3 rounded-xl bg-slate-800/40 border border-slate-800/60 flex items-center justify-between text-xs"
                >
                  <div className="min-w-0 pr-2">
                    <div className="font-medium text-slate-200 truncate flex items-center gap-1.5">
                      <span className={`w-2 h-2 rounded-full ${cont.running ? 'bg-emerald-400' : 'bg-slate-500'}`} />
                      {cont.name}
                    </div>
                    <div className="text-[11px] text-slate-400 font-mono truncate">
                      {cont.image || 'docker image'}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="font-mono text-cyan-400 font-medium">
                      {metric ? `${metric.cpu_percent.toFixed(1)}% CPU` : '-'}
                    </div>
                    <div className="text-[10px] text-slate-400 font-mono">
                      {metric ? `${metric.memory_percent.toFixed(1)}% RAM` : '-'}
                    </div>
                  </div>
                </div>
              );
            })}
            {containers.length === 0 && (
              <div className="text-center py-8 text-slate-500 text-xs font-mono">
                No containers discovered
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Lower Grids: Active Incidents & Recent Audit Events */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Active Incidents */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-rose-400" />
              Active Anomalies & Incidents
            </h2>
            <Link
              to="/incidents"
              className="text-xs text-cyan-400 hover:text-cyan-300 font-mono flex items-center gap-1"
            >
              View all ({incidents.length}) <ArrowUpRight className="w-3 h-3" />
            </Link>
          </div>

          <div className="space-y-2.5 flex-1">
            {openIncidents.slice(0, 4).map((inc) => (
              <div
                key={inc.id}
                className="p-3 rounded-xl bg-slate-800/30 border border-slate-800/60 flex items-center justify-between text-xs"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <Badge variant={inc.severity === 'critical' ? 'danger' : 'warning'}>
                      {inc.severity.toUpperCase()}
                    </Badge>
                    <span className="font-medium text-slate-200">{inc.container_name}</span>
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1 font-mono">
                    {inc.metric_name}: observed {inc.observed_value.toFixed(1)}% (threshold {inc.threshold_value.toFixed(1)}%)
                  </div>
                </div>
                <Link
                  to={`/diagnosis?incident_id=${inc.id}`}
                  className="px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 text-[11px] font-mono transition-colors"
                >
                  Diagnose
                </Link>
              </div>
            ))}
            {openIncidents.length === 0 && (
              <div className="text-center py-8 text-emerald-400/80 text-xs font-mono flex flex-col items-center gap-2">
                <CheckCircle2 className="w-6 h-6 text-emerald-400" />
                All monitored containers operating within normal thresholds
              </div>
            )}
          </div>
        </div>

        {/* Recent Audit Trail */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Clock className="w-4 h-4 text-cyan-400" />
              Live Audit Stream
            </h2>
            <Link
              to="/audit-logs"
              className="text-xs text-cyan-400 hover:text-cyan-300 font-mono flex items-center gap-1"
            >
              Full trail <ArrowUpRight className="w-3 h-3" />
            </Link>
          </div>

          <div className="space-y-2.5 flex-1">
            {auditEvents.slice(0, 4).map((evt) => (
              <div
                key={evt.id}
                className="p-3 rounded-xl bg-slate-800/30 border border-slate-800/60 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-cyan-400 font-medium">{evt.event_type}</span>
                  <span className="text-[10px] text-slate-400 font-mono">
                    {new Date(evt.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 mt-1 flex items-center justify-between">
                  <span>
                    Resource: <strong className="text-slate-300 font-mono">{evt.resource_type}</strong> ({evt.resource_id})
                  </span>
                  <span className="text-slate-400 font-mono text-[10px]">actor: {evt.actor}</span>
                </div>
              </div>
            ))}
            {auditEvents.length === 0 && (
              <div className="text-center py-8 text-slate-500 text-xs font-mono">
                No audit events recorded yet
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
