import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FlaskConical,
  Server,
  Activity,
  AlertTriangle,
  Brain,
  ShieldAlert,
  History,
  CheckCircle2,
  XCircle,
  Play,
  RotateCcw,
  Zap,
  ArrowRight,
  Info,
  Clock,
  Cpu,
  HardDrive,
  Shield,
  Layers,
} from 'lucide-react';
import { getDemoScenarios, getDemoStatus, startDemoScenario, resetDemoState } from '../services/api';
import { DemoScenario, DemoStatusResponse } from '../types';
import { Badge } from '../components/common/Badge';
import { ConfirmModal } from '../components/common/ConfirmModal';
import { useConnection } from '../context/ConnectionContext';
import { useToast } from '../context/ToastContext';

export const DemoLab: React.FC = () => {
  const { refreshKey, triggerRefresh } = useConnection();
  const { addToast } = useToast();

  const [scenarios, setScenarios] = useState<DemoScenario[]>([]);
  const [status, setStatus] = useState<DemoStatusResponse | null>(null);
  const [selectedScenario, setSelectedScenario] = useState<DemoScenario | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [isResetting, setIsResetting] = useState(false);
  const [loading, setLoading] = useState(true);

  // Poll demo status: 2s while running for smooth countdown, otherwise 5s
  useEffect(() => {
    let mounted = true;

    const loadData = async () => {
      try {
        const [scenRes, statRes] = await Promise.all([
          getDemoScenarios().catch(() => ({ target: 'autoheal-target', scenarios: [] })),
          getDemoStatus().catch(() => null),
        ]);

        if (mounted) {
          setScenarios(scenRes.scenarios || []);
          if (statRes) setStatus(statRes);
          setLoading(false);
        }
      } catch (err) {
        console.error('Failed to load demo data', err);
        if (mounted) setLoading(false);
      }
    };

    loadData();
    const pollInterval = status?.scenario_status === 'RUNNING' ? 2000 : 5000;
    const interval = setInterval(loadData, pollInterval);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, [refreshKey, status?.scenario_status]);

  const handleStartScenario = async () => {
    if (!selectedScenario) return;
    setIsStarting(true);
    try {
      await startDemoScenario(selectedScenario.id);
      addToast(
        'warning',
        `Scenario Started: ${selectedScenario.name}`,
        `Injected bounded workload into ${selectedScenario.target}. Watch live telemetry spike.`
      );
      setSelectedScenario(null);
      triggerRefresh();
      // Fast refresh status
      const updated = await getDemoStatus();
      setStatus(updated);
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Failed to start scenario';
      addToast('error', 'Scenario Trigger Failed', msg);
    } finally {
      setIsStarting(false);
    }
  };

  const handleReset = async () => {
    setIsResetting(true);
    try {
      await resetDemoState();
      addToast('success', 'Demonstration Reset', 'All simulated workloads and fault flags have been cleared.');
      triggerRefresh();
      const updated = await getDemoStatus();
      setStatus(updated);
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Failed to reset demo state';
      addToast('error', 'Reset Failed', msg);
    } finally {
      setIsResetting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Target Container Banner & Safety Protocol */}
      <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-2 rounded-xl bg-cyan-500/10 text-cyan-400">
              <FlaskConical className="w-5 h-5" />
            </span>
            <div>
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                Controlled Demonstration Lab
                <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                  Target: autoheal-target
                </span>
              </h2>
              <p className="text-xs text-slate-400 font-mono mt-0.5">
                Safe, bounded fault injection on the dedicated test container (port 8001). Isolated from host and production services.
              </p>
            </div>
          </div>
        </div>

        <button
          onClick={handleReset}
          disabled={isResetting}
          className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-mono transition-all cursor-pointer disabled:opacity-50"
        >
          <RotateCcw className={`w-3.5 h-3.5 ${isResetting ? 'animate-spin' : ''}`} />
          Reset Simulation State
        </button>
      </div>

      {/* Active Lifecycle Alert Banner */}
      {status?.scenario_status === 'RUNNING' && (
        <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-between text-xs font-mono text-amber-300">
          <div className="flex items-center gap-2.5">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-400 animate-pulse" />
            <span>
              Fault Scenario <strong className="text-white font-bold">{status.active_scenario}</strong> is currently RUNNING inside {status.target_container}.
              Workload active: <strong className="text-amber-200">{status.workload_running ? 'YES' : 'Winding Down'}</strong>.
            </span>
          </div>
          <div className="flex items-center gap-2 bg-amber-500/20 px-3 py-1 rounded-xl border border-amber-500/40 text-amber-200 font-bold">
            <Clock className="w-3.5 h-3.5" />
            <span>{status.scenario_remaining_seconds}s remaining</span>
          </div>
        </div>
      )}

      {status?.scenario_status === 'COMPLETED' && (
        <div className="p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between text-xs font-mono text-emerald-300">
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>
              Scenario <strong className="text-white font-bold">{status.last_completed_scenario}</strong> completed.
              Workload has terminated and container metrics returned to baseline.
            </span>
          </div>
          <button
            onClick={handleReset}
            className="px-3 py-1 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-200 border border-emerald-500/40 rounded-lg transition-colors cursor-pointer"
          >
            Reset to Idle
          </button>
        </div>
      )}

      {/* Target Container Identity & Real-Time Status Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 font-mono text-xs">
        {/* Container Status */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400">Target Container:</div>
          <div className="text-sm font-bold text-white mt-1 flex items-center gap-1.5 font-sans">
            <Server className="w-4 h-4 text-cyan-400" />
            {status?.target_container || 'autoheal-target'}
          </div>
          <div className="mt-2 text-[11px] text-slate-400 flex justify-between">
            <span>Docker State:</span>
            <Badge variant={status?.container_online ? 'success' : 'danger'}>
              {status?.container_state.toUpperCase() || 'UNKNOWN'}
            </Badge>
          </div>
        </div>

        {/* Application Health (Independent from scenario) */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400">Port 8001 HTTP Health:</div>
          <div className="text-sm font-bold mt-1 flex items-center gap-1.5 font-sans">
            {status?.application_health === 'healthy' ? (
              <span className="text-emerald-400 flex items-center gap-1">
                <CheckCircle2 className="w-4 h-4" /> Healthy
              </span>
            ) : (
              <span className="text-rose-400 flex items-center gap-1">
                <XCircle className="w-4 h-4" /> {status?.application_health || 'Unreachable'}
              </span>
            )}
          </div>
          <div className="mt-2 text-[11px] text-slate-400 flex justify-between">
            <span>HTTP Status:</span>
            <span className={status?.application_health === 'healthy' ? 'text-emerald-300' : 'text-rose-300'}>
              {status?.application_health === 'healthy' ? '200 OK' : '503 / Degraded'}
            </span>
          </div>
        </div>

        {/* Scenario Lifecycle & Countdown */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800">
          <div className="flex items-center justify-between text-slate-400">
            <span>Scenario Lifecycle:</span>
            <Badge
              variant={
                status?.scenario_status === 'RUNNING'
                  ? 'warning'
                  : status?.scenario_status === 'COMPLETED'
                  ? 'success'
                  : status?.scenario_status === 'FAILED'
                  ? 'danger'
                  : 'neutral'
              }
            >
              {status?.scenario_status || 'IDLE'}
            </Badge>
          </div>
          <div className="text-sm font-bold mt-1 font-sans text-white truncate">
            {status?.active_scenario
              ? status.active_scenario
              : status?.last_completed_scenario
              ? `Last: ${status.last_completed_scenario}`
              : 'Idle (Ready)'}
          </div>
          <div className="mt-2 text-[11px] text-slate-400 flex justify-between">
            {status?.scenario_status === 'RUNNING' ? (
              <>
                <span>Countdown:</span>
                <span className="text-amber-400 font-bold">{status.scenario_remaining_seconds}s left</span>
              </>
            ) : (
              <>
                <span>Workload:</span>
                <span className={status?.workload_running ? 'text-amber-400' : 'text-slate-500'}>
                  {status?.workload_running ? '● Active' : '○ Inactive'}
                </span>
              </>
            )}
          </div>
        </div>

        {/* Live Docker Telemetry Metrics */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400">Docker Live Metrics:</div>
          <div className="flex items-baseline justify-between mt-1 font-mono">
            <div>
              <span className="text-[10px] text-slate-400 block">CPU:</span>
              <span
                className={`text-lg font-bold ${
                  (status?.latest_telemetry?.cpu_percent || 0) >= 80 ? 'text-rose-400' : 'text-cyan-400'
                }`}
              >
                {status?.latest_telemetry?.cpu_percent.toFixed(2) || '0.00'}%
              </span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400 block">Memory:</span>
              <span
                className={`text-lg font-bold ${
                  (status?.latest_telemetry?.memory_percent || 0) >= 80 ? 'text-rose-400' : 'text-purple-400'
                }`}
              >
                {status?.latest_telemetry?.memory_percent.toFixed(2) || '0.00'}%
              </span>
            </div>
          </div>
          <div className="mt-2 text-[10px] text-slate-400 flex justify-between border-t border-slate-800/80 pt-1">
            <span>Warn: 80%</span>
            <span>Limit: 512MB</span>
          </div>
        </div>
      </div>

      {/* End-to-End Workflow Pipeline Tracker */}
      <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Activity className="w-4 h-4 text-cyan-400" />
          Live Demonstration Lifecycle Tracker
        </h3>
        <p className="text-xs text-slate-400 font-mono">
          Observe how the platform transitions through detection, diagnosis, approval, and verified recovery
        </p>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-2">
          {/* Step 1: Anomaly State */}
          <div
            className={`p-3 rounded-xl border text-xs font-mono space-y-1.5 ${
              status?.active_incident
                ? 'bg-rose-950/20 border-rose-500/40 text-rose-200'
                : 'bg-slate-800/30 border-slate-800 text-slate-400'
            }`}
          >
            <div className="font-bold flex items-center justify-between">
              <span>1. Incident Anomaly</span>
              {status?.active_incident && <span className="w-2 h-2 rounded-full bg-rose-400 animate-pulse" />}
            </div>
            <div>
              {status?.active_incident ? (
                <span>
                  Incident #{status.active_incident.id} ({status.active_incident.metric_name}:{' '}
                  {status.active_incident.observed_value.toFixed(1)}%)
                </span>
              ) : (
                <span className="text-slate-500">No active incident</span>
              )}
            </div>
            {status?.active_incident && (
              <Link to="/incidents" className="text-cyan-400 hover:underline flex items-center gap-1 pt-1">
                View in Incidents <ArrowRight className="w-3 h-3" />
              </Link>
            )}
          </div>

          {/* Step 2: Diagnosis State */}
          <div
            className={`p-3 rounded-xl border text-xs font-mono space-y-1.5 ${
              status?.active_incident
                ? 'bg-cyan-950/20 border-cyan-500/40 text-cyan-200'
                : 'bg-slate-800/30 border-slate-800 text-slate-400'
            }`}
          >
            <div className="font-bold flex items-center justify-between">
              <span>2. Root Cause RCA</span>
              {status?.active_incident && <Brain className="w-3.5 h-3.5 text-cyan-400" />}
            </div>
            <div>
              {status?.active_incident ? (
                <span>Evidence synthesized from Docker logs & metrics</span>
              ) : (
                <span className="text-slate-500">Awaiting incident</span>
              )}
            </div>
            {status?.active_incident && (
              <Link
                to={`/diagnosis?incident_id=${status.active_incident.id}`}
                className="text-cyan-400 hover:underline flex items-center gap-1 pt-1"
              >
                Inspect Diagnosis <ArrowRight className="w-3 h-3" />
              </Link>
            )}
          </div>

          {/* Step 3: Approval Gate */}
          <div
            className={`p-3 rounded-xl border text-xs font-mono space-y-1.5 ${
              status?.active_approval
                ? 'bg-amber-950/20 border-amber-500/40 text-amber-200'
                : 'bg-slate-800/30 border-slate-800 text-slate-400'
            }`}
          >
            <div className="font-bold flex items-center justify-between">
              <span>3. Human Approval</span>
              {status?.active_approval && <ShieldAlert className="w-3.5 h-3.5 text-amber-400" />}
            </div>
            <div>
              {status?.active_approval ? (
                <span>
                  Approval #{status.active_approval.id} ({status.active_approval.status.toUpperCase()})
                </span>
              ) : (
                <span className="text-slate-500">No active request</span>
              )}
            </div>
            {status?.active_approval && (
              <Link to="/recovery-center" className="text-amber-400 hover:underline flex items-center gap-1 pt-1">
                Open Recovery Center <ArrowRight className="w-3 h-3" />
              </Link>
            )}
          </div>

          {/* Step 4: Recovery History */}
          <div className="p-3 rounded-xl border bg-slate-800/30 border-slate-800 text-xs font-mono space-y-1.5 text-slate-300">
            <div className="font-bold flex items-center justify-between">
              <span>4. Verified Recovery</span>
              <History className="w-3.5 h-3.5 text-slate-400" />
            </div>
            <div>
              {status?.latest_recovery ? (
                <span>
                  Latest: #{status.latest_recovery.id} ({status.latest_recovery.status.toUpperCase()})
                </span>
              ) : (
                <span className="text-slate-500">No executions yet</span>
              )}
            </div>
            <Link to="/recovery-history" className="text-cyan-400 hover:underline flex items-center gap-1 pt-1">
              View History Log <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
        </div>
      </div>

      {/* Available Demonstration Scenarios */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-white flex items-center gap-2">
            <Zap className="w-4 h-4 text-cyan-400" />
            Controlled Fault Injection Scenarios
          </h3>
          <span className="text-xs font-mono text-slate-400">
            {scenarios.length} Pre-Configured Lab Workloads
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {scenarios.map((scen) => (
            <div
              key={scen.id}
              className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 hover:border-slate-700 flex flex-col justify-between space-y-4 transition-all"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                    {scen.name}
                  </h4>
                  <Badge variant={scen.expected_severity === 'critical' ? 'danger' : 'warning'}>
                    {scen.expected_severity.toUpperCase()}
                  </Badge>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed font-sans">
                  {scen.description}
                </p>
                <div className="text-[11px] font-mono text-slate-400 pt-1 flex flex-wrap gap-4">
                  <span>Target: <strong className="text-cyan-300">{scen.target}</strong></span>
                  <span>Metric: <strong className="text-slate-200">{scen.metric}</strong></span>
                  <span>Duration: <strong className="text-slate-200">{scen.duration_seconds}s</strong></span>
                </div>
              </div>

              <div className="pt-2 border-t border-slate-800/60 flex items-center justify-end">
                <button
                  disabled={status?.scenario_status === 'RUNNING'}
                  onClick={() => setSelectedScenario(scen)}
                  className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-mono font-medium transition-all ${
                    status?.scenario_status === 'RUNNING'
                      ? 'bg-slate-800 text-slate-500 border border-slate-700 cursor-not-allowed opacity-60'
                      : 'bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-300 border border-cyan-500/30 cursor-pointer'
                  }`}
                  title={
                    status?.scenario_status === 'RUNNING'
                      ? `Scenario '${status.active_scenario}' is currently running`
                      : 'Inject fault scenario into autoheal-target'
                  }
                >
                  <Play className="w-3.5 h-3.5" />
                  {status?.scenario_status === 'RUNNING' && status?.active_scenario === scen.id
                    ? `Running (${status.scenario_remaining_seconds}s)`
                    : status?.scenario_status === 'RUNNING'
                    ? 'Workload Locked'
                    : 'Inject Fault Scenario'}
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Safety Notice Footer */}
      <div className="p-4 rounded-xl bg-slate-950/40 border border-slate-800 text-xs font-mono text-slate-400 flex items-start gap-2.5">
        <Shield className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
        <div>
          <strong className="text-slate-300">Safety Policy Enforcement:</strong> Direct container restarts or unvetted mutations cannot be initiated from the Demo Lab. All remediation workflows are strictly routed through the human approval gate in the Recovery Center.
        </div>
      </div>

      {/* Explicit Confirmation Modal */}
      {selectedScenario && (
        <ConfirmModal
          isOpen={true}
          title={`Inject Fault: ${selectedScenario.name}`}
          message={`You are about to start a bounded ${selectedScenario.name} workload on ${selectedScenario.target}. This will generate real container telemetry to be collected by the Docker monitoring worker, escalating into an anomaly incident after 3 consecutive samples.`}
          confirmText={isStarting ? 'Starting Scenario...' : 'Confirm Fault Injection'}
          cancelText="Cancel"
          confirmVariant="primary"
          isLoading={isStarting}
          onConfirm={handleStartScenario}
          onClose={() => !isStarting && setSelectedScenario(null)}
        />
      )}
    </div>
  );
};
