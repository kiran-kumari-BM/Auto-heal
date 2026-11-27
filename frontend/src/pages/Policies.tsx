import React, { useEffect, useState } from 'react';
import {
  Sliders,
  ShieldCheck,
  Lock,
  Clock,
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  FileCheck,
} from 'lucide-react';
import { getPolicies } from '../services/api';
import { RecoveryPolicy } from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';

export const Policies: React.FC = () => {
  const { refreshKey } = useConnection();
  const [policies, setPolicies] = useState<RecoveryPolicy[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    getPolicies()
      .then((res) => {
        if (mounted) {
          setPolicies(res.policies || []);
          setLoading(false);
        }
      })
      .catch((err) => {
        console.error('Failed to load policies', err);
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [refreshKey]);

  return (
    <div className="space-y-6">
      {/* Header Info */}
      <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Sliders className="w-5 h-5 text-cyan-400" />
          Active Self-Healing Recovery Policies
        </h2>
        <p className="text-xs text-slate-400 font-mono mt-1 leading-relaxed">
          Policies dictate how the AutoHeal engine mitigates anomalous container behavior. All policies enforce atomic single-use approvals, database-level container locking, strict attempt budgets, and cooldown timers to prevent cascading restart loops.
        </p>
      </div>

      {/* Safety Guardrails Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 space-y-2">
          <div className="flex items-center gap-2 text-cyan-400 font-semibold text-sm">
            <Lock className="w-4 h-4" /> Single-Use Approvals
          </div>
          <p className="text-xs text-slate-400 font-sans leading-relaxed">
            Atomic conditional transition from approved to executing ensures that only one worker can execute a given approval. Re-execution is rejected with HTTP 409 Conflict.
          </p>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 space-y-2">
          <div className="flex items-center gap-2 text-purple-400 font-semibold text-sm">
            <ShieldCheck className="w-4 h-4" /> Container-Level Locking
          </div>
          <p className="text-xs text-slate-400 font-sans leading-relaxed">
            A database lock with lease expiry prevents concurrent recovery actions on the same container across distributed workers or simultaneous approvals.
          </p>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 space-y-2">
          <div className="flex items-center gap-2 text-amber-400 font-semibold text-sm">
            <Clock className="w-4 h-4" /> Cooldown & Attempt Limits
          </div>
          <p className="text-xs text-slate-400 font-sans leading-relaxed">
            Recovery attempts are capped per container per window (default 3 attempts), with enforced cooldown intervals to stop thrashing and flapping.
          </p>
        </div>
      </div>

      {/* Policies Table */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
        <div className="p-4 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">Configured Remediation Policies</h3>
          <span className="text-xs font-mono text-cyan-400">
            {policies.length} Active Rules
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/40 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
              <tr>
                <th className="px-6 py-3.5">Policy ID</th>
                <th className="px-6 py-3.5">Policy Name</th>
                <th className="px-6 py-3.5">Target Scope</th>
                <th className="px-6 py-3.5">Remediation Action</th>
                <th className="px-6 py-3.5">Human Approval</th>
                <th className="px-6 py-3.5">Max Attempts</th>
                <th className="px-6 py-3.5">Cooldown Period</th>
                <th className="px-6 py-3.5 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {policies.map((pol) => (
                <tr key={pol.id} className="hover:bg-slate-800/30 transition-colors">
                  <td className="px-6 py-4 font-bold text-slate-200">#{pol.id}</td>

                  <td className="px-6 py-4 font-sans font-semibold text-slate-100">
                    {pol.policy_name}
                  </td>

                  <td className="px-6 py-4">
                    <span className="px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                      {pol.target_label || 'all containers'}
                    </span>
                  </td>

                  <td className="px-6 py-4 text-purple-300 font-medium">
                    {pol.action}
                  </td>

                  <td className="px-6 py-4">
                    <Badge variant={pol.requires_approval ? 'warning' : 'neutral'}>
                      {pol.requires_approval ? 'MANDATORY' : 'AUTOMATED'}
                    </Badge>
                  </td>

                  <td className="px-6 py-4 text-slate-300">
                    {pol.max_attempts} attempts / window
                  </td>

                  <td className="px-6 py-4 text-slate-400">
                    {pol.cooldown_seconds}s
                  </td>

                  <td className="px-6 py-4 text-right">
                    <Badge variant={pol.enabled ? 'success' : 'neutral'}>
                      {pol.enabled ? 'ACTIVE' : 'DISABLED'}
                    </Badge>
                  </td>
                </tr>
              ))}
              {policies.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-slate-500 font-mono text-xs">
                    No policies configured in the policy engine.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
