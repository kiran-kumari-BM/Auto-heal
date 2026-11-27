import React, { useEffect, useState, useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  AlertCircle,
  CheckCircle2,
  Search,
  Brain,
  ShieldAlert,
  ArrowRight,
  Filter,
  Clock,
  Layers,
  History,
  XCircle,
  Play,
  ShieldCheck,
  Activity,
  FileText,
} from 'lucide-react';
import { getIncidents, requestApproval, getIncidentTimeline } from '../services/api';
import { Incident, IncidentTimelineResponse, TimelineEvent } from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';
import { useToast } from '../context/ToastContext';

export const Incidents: React.FC = () => {
  const { refreshKey, triggerRefresh } = useConnection();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'open' | 'resolved'>('all');
  const [severityFilter, setSeverityFilter] = useState<'all' | 'warning' | 'critical'>('all');
  const [requestingId, setRequestingId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  // Incident Timeline Modal State
  const [timelineIncident, setTimelineIncident] = useState<Incident | null>(null);
  const [timelineData, setTimelineData] = useState<IncidentTimelineResponse | null>(null);
  const [timelineLoading, setTimelineLoading] = useState<boolean>(false);

  const handleOpenTimeline = async (incident: Incident) => {
    setTimelineIncident(incident);
    setTimelineData(null);
    setTimelineLoading(true);
    try {
      const res = await getIncidentTimeline(incident.id);
      setTimelineData(res);
    } catch (err: any) {
      console.error('Failed to load incident timeline', err);
      addToast('error', 'Timeline Error', err.response?.data?.detail || err.message || 'Failed to fetch timeline');
    } finally {
      setTimelineLoading(false);
    }
  };

  useEffect(() => {
    let mounted = true;
    getIncidents({ limit: 100 })
      .then((res) => {
        if (mounted) {
          setIncidents(res.incidents || []);
          setLoading(false);
        }
      })
      .catch((err) => {
        console.error('Error fetching incidents', err);
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [refreshKey]);

  const handleRequestRemediation = async (incident: Incident) => {
    setRequestingId(incident.id);
    try {
      await requestApproval(incident.id, 'restart_container');
      addToast('success', 'Remediation Requested', `Created approval request for ${incident.container_name}`);
      triggerRefresh();
      navigate('/recovery-center');
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Failed to request approval';
      addToast('error', 'Request Failed', msg);
    } finally {
      setRequestingId(null);
    }
  };

  const filteredIncidents = useMemo(() => {
    return incidents.filter((inc) => {
      const matchesSearch =
        inc.container_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        inc.metric_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        inc.id.toString().includes(searchTerm);

      const matchesStatus =
        statusFilter === 'all' ? true : inc.status === statusFilter;

      const matchesSeverity =
        severityFilter === 'all' ? true : inc.severity === severityFilter;

      return matchesSearch && matchesStatus && matchesSeverity;
    });
  }, [incidents, searchTerm, statusFilter, severityFilter]);

  const openCount = incidents.filter((i) => i.status === 'open').length;
  const resolvedCount = incidents.filter((i) => i.status === 'resolved').length;
  const criticalCount = incidents.filter((i) => i.severity === 'critical' && i.status === 'open').length;

  return (
    <div className="space-y-6">
      {/* Stats Bar */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-400 font-mono">Total Recorded</div>
            <div className="text-2xl font-bold font-mono text-white mt-1">{incidents.length}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-slate-800 text-slate-400">
            <Layers className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-400 font-mono">Open / Active</div>
            <div className={`text-2xl font-bold font-mono mt-1 ${openCount > 0 ? 'text-amber-400' : 'text-slate-400'}`}>
              {openCount}
            </div>
          </div>
          <div className="p-2.5 rounded-xl bg-amber-500/10 text-amber-400">
            <AlertTriangle className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-400 font-mono">Active Critical</div>
            <div className={`text-2xl font-bold font-mono mt-1 ${criticalCount > 0 ? 'text-rose-400' : 'text-slate-400'}`}>
              {criticalCount}
            </div>
          </div>
          <div className="p-2.5 rounded-xl bg-rose-500/10 text-rose-400">
            <AlertCircle className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-400 font-mono">Auto-Resolved</div>
            <div className="text-2xl font-bold font-mono text-emerald-400 mt-1">{resolvedCount}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-400">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4 rounded-xl bg-slate-900/60 border border-slate-800/80">
        <div className="relative flex-1 w-full sm:max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search by container name, metric, or incident ID..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg bg-slate-800/60 border border-slate-700/60 text-slate-200 placeholder-slate-400 text-xs focus:outline-none focus:border-cyan-500/60 font-mono transition-all"
          />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Status Filter */}
          <div className="flex items-center gap-1 bg-slate-800/40 p-1 rounded-xl border border-slate-800">
            {(['all', 'open', 'resolved'] as const).map((st) => (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`px-3 py-1 rounded-lg text-xs font-mono capitalize transition-all cursor-pointer ${
                  statusFilter === st
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {st}
              </button>
            ))}
          </div>

          {/* Severity Filter */}
          <div className="flex items-center gap-1 bg-slate-800/40 p-1 rounded-xl border border-slate-800">
            {(['all', 'warning', 'critical'] as const).map((sev) => (
              <button
                key={sev}
                onClick={() => setSeverityFilter(sev)}
                className={`px-3 py-1 rounded-lg text-xs font-mono capitalize transition-all cursor-pointer ${
                  severityFilter === sev
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {sev}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Incidents Table */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/60 border-b border-slate-800 text-slate-400 font-mono uppercase text-[11px] tracking-wider">
              <tr>
                <th className="px-6 py-3.5">ID</th>
                <th className="px-6 py-3.5">Target Container</th>
                <th className="px-6 py-3.5">Metric & Severity</th>
                <th className="px-6 py-3.5">Observed vs Limit</th>
                <th className="px-6 py-3.5">Anomaly Samples</th>
                <th className="px-6 py-3.5">Status</th>
                <th className="px-6 py-3.5">First / Last Seen</th>
                <th className="px-6 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {filteredIncidents.map((inc) => (
                <tr key={inc.id} className="hover:bg-slate-800/30 transition-colors">
                  <td className="px-6 py-4 font-bold text-slate-300">
                    #{inc.id}
                  </td>

                  <td className="px-6 py-4">
                    <div className="font-semibold text-slate-200 text-sm font-sans">
                      {inc.container_name}
                    </div>
                    <div className="text-[10px] text-slate-400 font-mono">
                      {inc.container_id.substring(0, 12)}
                    </div>
                  </td>

                  <td className="px-6 py-4">
                    <div className="flex items-center gap-2">
                      <Badge variant={inc.severity === 'critical' ? 'danger' : 'warning'}>
                        {inc.severity.toUpperCase()}
                      </Badge>
                      <span className="text-slate-300 font-sans">{inc.metric_name}</span>
                    </div>
                  </td>

                  <td className="px-6 py-4">
                    <span className="text-rose-400 font-bold">{inc.observed_value.toFixed(1)}%</span>
                    <span className="text-slate-500 mx-1">/</span>
                    <span className="text-slate-400">{inc.threshold_value.toFixed(1)}%</span>
                  </td>

                  <td className="px-6 py-4">
                    <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                      {inc.consecutive_samples} consecutive
                    </span>
                  </td>

                  <td className="px-6 py-4">
                    <Badge variant={inc.status === 'open' ? 'danger' : 'success'}>
                      {inc.status.toUpperCase()}
                    </Badge>
                    {inc.resolution_reason && (
                      <div className="text-[10px] text-emerald-400/80 mt-1 truncate max-w-xs" title={inc.resolution_reason}>
                        {inc.resolution_reason}
                      </div>
                    )}
                  </td>

                  <td className="px-6 py-4 text-[11px] text-slate-400">
                    <div>First: {new Date(inc.first_seen).toLocaleTimeString()}</div>
                    <div>Last: {new Date(inc.last_seen).toLocaleTimeString()}</div>
                  </td>

                  <td className="px-6 py-4 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button
                        onClick={() => handleOpenTimeline(inc)}
                        className="flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white border border-slate-700 text-xs font-mono transition-colors cursor-pointer"
                        title="View Chronological Incident Timeline"
                      >
                        <History className="w-3.5 h-3.5 text-cyan-400" />
                        Timeline
                      </button>

                      <Link
                        to={`/diagnosis?incident_id=${inc.id}`}
                        className="flex items-center gap-1 px-2.5 py-1 rounded bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 text-xs font-mono transition-colors"
                        title="Open Root Cause Diagnosis"
                      >
                        <Brain className="w-3.5 h-3.5" />
                        Diagnose
                      </Link>

                      {inc.status === 'open' && (
                        <button
                          onClick={() => handleRequestRemediation(inc)}
                          disabled={requestingId === inc.id}
                          className="flex items-center gap-1 px-2.5 py-1 rounded bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/40 text-xs font-mono transition-colors cursor-pointer disabled:opacity-50"
                          title="Submit Recovery Approval Request"
                        >
                          <ShieldAlert className="w-3.5 h-3.5" />
                          Remediate
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {filteredIncidents.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-slate-500 font-mono text-xs">
                    No incidents matching the selected criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {/* Incident Event Timeline Modal */}
      {timelineIncident && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-[#0f172a] border border-slate-700/80 rounded-2xl max-w-2xl w-full p-6 space-y-5 shadow-2xl my-8">
            {/* Modal Header */}
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-xl bg-cyan-500/10 text-cyan-400">
                  <History className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-white flex items-center gap-2">
                    Incident #{timelineIncident.id} Lifecycle Timeline
                    <Badge variant={timelineIncident.status === 'open' ? 'danger' : 'success'}>
                      {timelineIncident.status.toUpperCase()}
                    </Badge>
                  </h3>
                  <p className="text-xs text-slate-400 font-mono mt-0.5">
                    Target: <span className="text-cyan-300 font-semibold">{timelineIncident.container_name}</span> • Metric: {timelineIncident.metric_name}
                  </p>
                </div>
              </div>
              <button
                onClick={() => setTimelineIncident(null)}
                className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
              >
                ✕
              </button>
            </div>

            {/* Timeline Content */}
            {timelineLoading ? (
              <div className="py-12 flex flex-col items-center justify-center text-slate-400 text-xs font-mono gap-3">
                <Activity className="w-6 h-6 animate-spin text-cyan-400" />
                Aggregating authentic event timeline from audit trail...
              </div>
            ) : timelineData && timelineData.timeline.length > 0 ? (
              <div className="space-y-4 max-h-[60vh] overflow-y-auto pr-2">
                <div className="relative pl-6 space-y-6 before:absolute before:left-2.5 before:top-3 before:bottom-3 before:w-0.5 before:bg-slate-800">
                  {timelineData.timeline.map((evt: TimelineEvent, idx: number) => {
                    const isPassed = evt.phase === 'INCIDENT_RESOLVED' || evt.status === 'approved' || evt.status === 'succeeded';
                    const isFailed = evt.status === 'rejected' || evt.status === 'failed';

                    return (
                      <div key={idx} className="relative group">
                        {/* Event Node Icon */}
                        <div
                          className={`absolute -left-6 top-1 w-5 h-5 rounded-full flex items-center justify-center ring-4 ring-[#0f172a] ${
                            evt.phase === 'DETECTION'
                              ? 'bg-rose-500 text-white'
                              : evt.phase === 'APPROVAL_REQUESTED'
                              ? 'bg-amber-500 text-slate-950'
                              : isPassed
                              ? 'bg-emerald-500 text-slate-950'
                              : isFailed
                              ? 'bg-rose-500 text-white'
                              : 'bg-cyan-500 text-slate-950'
                          }`}
                        >
                          {evt.phase === 'DETECTION' ? (
                            <AlertTriangle className="w-3 h-3" />
                          ) : evt.phase === 'APPROVAL_REQUESTED' ? (
                            <Clock className="w-3 h-3" />
                          ) : evt.phase === 'APPROVAL_DECISION' ? (
                            <CheckCircle2 className="w-3 h-3" />
                          ) : evt.phase === 'RECOVERY_STARTED' ? (
                            <Play className="w-3 h-3 fill-current" />
                          ) : evt.phase === 'RECOVERY_COMPLETED' ? (
                            <ShieldCheck className="w-3 h-3" />
                          ) : (
                            <CheckCircle2 className="w-3 h-3" />
                          )}
                        </div>

                        {/* Event Card */}
                        <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800/80 space-y-1.5 font-mono text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-white font-sans flex items-center gap-2">
                              {evt.title || evt.phase.replace('_', ' ')}
                            </span>
                            <span className="text-[11px] text-slate-400">
                              {new Date(evt.timestamp).toLocaleString()}
                            </span>
                          </div>

                          <p className="text-slate-300 text-xs font-sans leading-relaxed">
                            {evt.description}
                          </p>

                          {/* Event Attribute Badges */}
                          <div className="flex flex-wrap gap-2 pt-1 text-[11px]">
                            {evt.actor && (
                              <span className="px-2 py-0.5 rounded bg-slate-950/60 border border-slate-800 text-slate-400">
                                <strong className="text-slate-300">actor:</strong> {evt.actor}
                              </span>
                            )}
                            {evt.action && (
                              <span className="px-2 py-0.5 rounded bg-slate-950/60 border border-slate-800 text-cyan-300">
                                <strong className="text-slate-300">action:</strong> {evt.action}
                              </span>
                            )}
                            {evt.status && (
                              <span className="px-2 py-0.5 rounded bg-slate-950/60 border border-slate-800 text-emerald-400">
                                <strong className="text-slate-300">status:</strong> {evt.status}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (
              <div className="py-8 text-center text-slate-500 font-mono text-xs">
                No lifecycle events recorded for this incident.
              </div>
            )}

            {/* Modal Footer */}
            <div className="flex items-center justify-end pt-4 border-t border-slate-800">
              <button
                onClick={() => setTimelineIncident(null)}
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium cursor-pointer transition-colors"
              >
                Close Timeline
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
