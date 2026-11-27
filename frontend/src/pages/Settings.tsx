import React from 'react';
import {
  Settings as SettingsIcon,
  Server,
  Activity,
  Sliders,
  Shield,
  Database,
  Cpu,
  Clock,
  CheckCircle,
} from 'lucide-react';
import { useConnection } from '../context/ConnectionContext';

export const Settings: React.FC = () => {
  const { isConnected, latencyMs } = useConnection();

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Title */}
      <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <SettingsIcon className="w-5 h-5 text-cyan-400" />
          AutoHeal Control Plane Diagnostics & Configuration
        </h2>
        <p className="text-xs text-slate-400 font-mono mt-1">
          System telemetry parameters, anomaly detector thresholds, and recovery safety constraints
        </p>
      </div>

      {/* Control Plane Health & Connection */}
      <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Server className="w-4 h-4 text-cyan-400" />
          Control Plane Service Status
        </h3>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs font-mono">
          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800">
            <div className="text-slate-400">FastAPI Backend Status:</div>
            <div className="mt-1 flex items-center gap-1.5 font-bold">
              {isConnected ? (
                <span className="text-emerald-400 flex items-center gap-1">
                  <CheckCircle className="w-3.5 h-3.5" /> Healthy
                </span>
              ) : (
                <span className="text-rose-400">Disconnected</span>
              )}
            </div>
          </div>

          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800">
            <div className="text-slate-400">Round-Trip Latency:</div>
            <div className="mt-1 font-bold text-cyan-400">
              {latencyMs !== null ? `${latencyMs} ms` : 'N/A'}
            </div>
          </div>

          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800">
            <div className="text-slate-400">Database Engine:</div>
            <div className="mt-1 font-bold text-slate-200">
              SQLite (autoheal.db)
            </div>
          </div>
        </div>
      </div>

      {/* Anomaly Detection Engine Parameters */}
      <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Activity className="w-4 h-4 text-cyan-400" />
          Anomaly Detection Engine Thresholds
        </h3>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs font-mono">
          <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 space-y-2">
            <div className="text-cyan-400 font-bold">CPU Utilization Thresholds</div>
            <div className="flex justify-between text-slate-300">
              <span>Warning Threshold:</span>
              <span className="text-amber-400">80.0%</span>
            </div>
            <div className="flex justify-between text-slate-300">
              <span>Critical Threshold:</span>
              <span className="text-rose-400">95.0%</span>
            </div>
            <div className="flex justify-between text-slate-300">
              <span>Trigger Persistence:</span>
              <span>3 consecutive abnormal samples</span>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 space-y-2">
            <div className="text-purple-400 font-bold">Memory Utilization Thresholds</div>
            <div className="flex justify-between text-slate-300">
              <span>Warning Threshold:</span>
              <span className="text-amber-400">80.0%</span>
            </div>
            <div className="flex justify-between text-slate-300">
              <span>Critical Threshold:</span>
              <span className="text-rose-400">95.0%</span>
            </div>
            <div className="flex justify-between text-slate-300">
              <span>Auto-Resolution Criterion:</span>
              <span className="text-emerald-400">3 consecutive healthy samples</span>
            </div>
          </div>
        </div>
      </div>

      {/* Recovery Controller Safeguards */}
      <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Shield className="w-4 h-4 text-cyan-400" />
          Safety & Concurrency Safeguards
        </h3>

        <div className="space-y-2 text-xs font-mono">
          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 flex justify-between items-center">
            <span className="text-slate-300">Single-Use Approval Enforcement:</span>
            <span className="text-emerald-400 font-bold">Atomic State Guard (HTTP 409 on replay)</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 flex justify-between items-center">
            <span className="text-slate-300">Container Lock Table:</span>
            <span className="text-emerald-400 font-bold">container_recovery_locks (Unique Index)</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 flex justify-between items-center">
            <span className="text-slate-300">Container Lock Lease Expiration:</span>
            <span className="text-cyan-400 font-bold">60 seconds (Auto-reconciliation)</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 flex justify-between items-center">
            <span className="text-slate-300">Default Recovery Cooldown:</span>
            <span className="text-cyan-400 font-bold">300 seconds</span>
          </div>
          <div className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 flex justify-between items-center">
            <span className="text-slate-300">Audit Trail Retention:</span>
            <span className="text-emerald-400 font-bold">Append-Only Immutable Records</span>
          </div>
        </div>
      </div>
    </div>
  );
};
