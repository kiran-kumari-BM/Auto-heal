import React, { useEffect, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  Brain,
  AlertTriangle,
  CheckCircle,
  ShieldAlert,
  ChevronDown,
  Terminal,
  Activity,
  Info,
  ListChecks,
} from 'lucide-react';
import { getIncidents, getIncidentDiagnosis, requestApproval } from '../services/api';
import { Incident, IncidentDiagnosis } from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';
import { useToast } from '../context/ToastContext';

export const Diagnosis: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { refreshKey, triggerRefresh } = useConnection();
  const { addToast } = useToast();

  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selectedIncidentId, setSelectedIncidentId] = useState<number | null>(null);
  const [diagnosis, setDiagnosis] = useState<IncidentDiagnosis | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [requesting, setRequesting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Load incidents list
  useEffect(() => {
    let mounted = true;
    getIncidents({ status: 'all', limit: 100 })
      .then((res) => {
        if (mounted) {
          const list = res.incidents || [];
          setIncidents(list);
          const urlId = searchParams.get('incident_id');
          if (urlId && list.some((i) => i.id === Number(urlId))) {
            setSelectedIncidentId(Number(urlId));
          } else if (list.length > 0 && !selectedIncidentId) {
            setSelectedIncidentId(list[0].id);
          }
        }
      })
      .catch((err) => {
        console.error('Failed to load incidents for diagnosis', err);
      });
    return () => {
      mounted = false;
    };
  }, []);

  // Fetch diagnosis when selectedIncidentId changes
  useEffect(() => {
    if (!selectedIncidentId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    getIncidentDiagnosis(selectedIncidentId)
      .then((res) => {
        setDiagnosis(res);
        setLoading(false);
      })
      .catch((err) => {
        const msg = err.response?.data?.detail || err.message || 'Failed to fetch incident diagnosis';
        setError(msg);
        setDiagnosis(null);
        setLoading(false);
      });
  }, [selectedIncidentId, refreshKey]);

  const handleSelectIncident = (id: number) => {
    setSelectedIncidentId(id);
    setSearchParams({ incident_id: id.toString() });
  };

  const handleRequestApproval = async () => {
    if (!selectedIncidentId || !diagnosis) return;
    setRequesting(true);
    try {
      await requestApproval(selectedIncidentId, 'restart_container');
      addToast('success', 'Recovery Approval Requested', `Created approval request for ${diagnosis.container_name}`);
      triggerRefresh();
      navigate('/recovery-center');
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Failed to request approval';
      addToast('error', 'Request Failed', msg);
    } finally {
      setRequesting(false);
    }
  };

  const selectedIncident = incidents.find((i) => i.id === selectedIncidentId);

  const getConfidenceBadgeVariant = (confidence: string) => {
    const c = confidence.toLowerCase();
    if (c === 'high') return 'success';
    if (c === 'medium') return 'warning';
    return 'neutral';
  };

  return (
    <div className="space-y-6">
      {/* Incident Selection Dropdown Bar */}
      <div className="p-4 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <label className="text-xs text-slate-400 font-mono flex items-center gap-1.5">
            <Brain className="w-4 h-4 text-cyan-400" /> Target Incident:
          </label>
          <div className="relative">
            <select
              value={selectedIncidentId || ''}
              onChange={(e) => handleSelectIncident(Number(e.target.value))}
              className="appearance-none bg-slate-800/80 border border-slate-700/80 rounded-xl px-4 py-2 pr-8 text-xs font-mono text-cyan-300 focus:outline-none focus:border-cyan-500 cursor-pointer"
            >
              {incidents.map((inc) => (
                <option key={inc.id} value={inc.id}>
                  #{inc.id} - {inc.container_name} ({inc.metric_name}: {inc.observed_value.toFixed(1)}%) - {inc.status.toUpperCase()}
                </option>
              ))}
              {incidents.length === 0 && (
                <option value="">No incidents recorded</option>
              )}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>

        {selectedIncident && (
          <div className="flex items-center gap-3 text-xs font-mono">
            <span className="text-slate-400">Status:</span>
            <Badge variant={selectedIncident.status === 'open' ? 'danger' : 'success'}>
              {selectedIncident.status.toUpperCase()}
            </Badge>
            <span className="text-slate-400">Severity:</span>
            <Badge variant={selectedIncident.severity === 'critical' ? 'danger' : 'warning'}>
              {selectedIncident.severity.toUpperCase()}
            </Badge>
          </div>
        )}
      </div>

      {loading ? (
        <div className="p-16 rounded-2xl bg-slate-900/60 border border-slate-800 text-center font-mono text-slate-400 text-xs">
          Loading diagnostic telemetry and container logs...
        </div>
      ) : error ? (
        <div className="p-8 rounded-2xl bg-slate-900/60 border border-rose-500/30 text-center font-mono text-rose-400 text-xs">
          {error}
        </div>
      ) : diagnosis ? (
        <div className="space-y-6">
          {/* Root Cause Synthesis Card */}
          <div className="p-6 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-3">
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                <Brain className="w-5 h-5 text-cyan-400" />
                Root Cause Synthesis
              </h2>
              {diagnosis.confidence && (
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-400 font-mono">Backend Confidence:</span>
                  <Badge variant={getConfidenceBadgeVariant(diagnosis.confidence)}>
                    {diagnosis.confidence.toUpperCase()} CONFIDENCE
                  </Badge>
                </div>
              )}
            </div>

            <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/60 space-y-2">
              <div className="text-sm font-semibold text-slate-100 font-sans">
                {diagnosis.diagnosis}
              </div>
              <div className="text-xs text-slate-400 font-mono flex flex-wrap gap-4 pt-1">
                <span>Target: <strong className="text-cyan-300">{diagnosis.container_name}</strong></span>
                <span>Trigger Metric: <strong className="text-slate-300">{diagnosis.metric_name}</strong></span>
                <span>Severity: <strong className={diagnosis.severity === 'critical' ? 'text-rose-400' : 'text-amber-400'}>{diagnosis.severity.toUpperCase()}</strong></span>
              </div>
            </div>
          </div>

          {/* Diagnostic Evidence & Logs */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Correlated Telemetry Evidence */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col space-y-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-400" />
                Telemetry Evidence
              </h3>
              <p className="text-xs text-slate-400 font-mono">
                Multivariate metrics analyzed by the backend diagnostic engine
              </p>

              <div className="space-y-2 flex-1">
                {diagnosis.evidence && diagnosis.evidence.length > 0 ? (
                  diagnosis.evidence.map((item, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 text-xs text-slate-300 font-mono flex items-start gap-2"
                    >
                      <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 mt-1.5 shrink-0" />
                      <span>{item}</span>
                    </div>
                  ))
                ) : (
                  <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 text-xs text-slate-400 font-mono">
                    No telemetry evidence points returned.
                  </div>
                )}
              </div>
            </div>

            {/* Container Log Evidence */}
            <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-emerald-400" />
                  Container Log Evidence
                </h3>
                {diagnosis.log_evidence && (
                  <span className="text-[11px] font-mono text-slate-400">
                    {diagnosis.log_evidence.lines_scanned} lines scanned
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-400 font-mono">
                Real Docker container log inspection (last 100 lines)
              </p>

              <div className="flex-1 bg-black/60 rounded-xl p-3 border border-slate-800 font-mono text-[11px] text-emerald-400/90 overflow-y-auto max-h-56 space-y-1">
                {diagnosis.log_evidence?.matching_lines && diagnosis.log_evidence.matching_lines.length > 0 ? (
                  diagnosis.log_evidence.matching_lines.map((line, idx) => (
                    <div key={idx} className="whitespace-pre-wrap break-all">
                      {line}
                    </div>
                  ))
                ) : diagnosis.log_evidence?.available ? (
                  <div className="text-slate-400 italic">
                    Container logs inspected successfully. No matching error keywords found in the scanned window.
                  </div>
                ) : (
                  <div className="text-slate-500 italic">
                    {diagnosis.log_evidence?.error || 'Container logs were not available.'}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Possible Causes & Remediation Action */}
          <div className="p-6 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div>
                <h3 className="text-base font-semibold text-white flex items-center gap-2">
                  <ListChecks className="w-5 h-5 text-amber-400" />
                  Identified Hypotheses & Remediation
                </h3>
                <p className="text-xs text-slate-400 font-mono mt-0.5">
                  Backend root cause hypotheses and self-healing action
                </p>
              </div>

              {selectedIncident?.status === 'open' && (
                <button
                  onClick={handleRequestApproval}
                  disabled={requesting}
                  className="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-slate-950 font-semibold text-xs transition-all shadow-lg shadow-amber-500/20 cursor-pointer disabled:opacity-50"
                >
                  <ShieldAlert className="w-4 h-4" />
                  {requesting ? 'Requesting...' : 'Request Recovery Approval'}
                </button>
              )}
            </div>

            <div className="space-y-2">
              {diagnosis.possible_causes && diagnosis.possible_causes.length > 0 ? (
                diagnosis.possible_causes.map((cause, idx) => (
                  <div
                    key={idx}
                    className="p-3 rounded-xl bg-slate-800/40 border border-slate-800/60 flex items-start gap-3 text-xs"
                  >
                    <span className="w-6 h-6 rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 flex items-center justify-center font-mono text-[11px] font-bold shrink-0 mt-0.5">
                      {idx + 1}
                    </span>
                    <span className="text-slate-200">{cause}</span>
                  </div>
                ))
              ) : (
                <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800/60 text-xs text-slate-400 font-mono">
                  No specific hypotheses identified beyond observed metric threshold breach.
                </div>
              )}
            </div>

            {/* Diagnostic Limitations */}
            {diagnosis.limitations && diagnosis.limitations.length > 0 && (
              <div className="p-3.5 rounded-xl bg-slate-950/40 border border-slate-800/80 text-xs font-mono text-slate-400 flex items-start gap-2.5">
                <Info className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <strong className="text-slate-300">Diagnostic Limitations:</strong>
                  <ul className="list-disc list-inside space-y-0.5 pl-1">
                    {diagnosis.limitations.map((lim, idx) => (
                      <li key={idx}>{lim}</li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="p-16 rounded-2xl bg-slate-900/60 border border-slate-800 text-center font-mono text-slate-500 text-xs">
          Select an incident to view automated root cause diagnosis.
        </div>
      )}
    </div>
  );
};
