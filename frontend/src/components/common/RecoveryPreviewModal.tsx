import React from 'react';
import {
  Shield,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Clock,
  Layers,
  Server,
  Zap,
  CheckCircle2,
  XCircle,
  HelpCircle,
  Activity,
  Lock,
} from 'lucide-react';
import { RecoveryPreviewResponse } from '../../types';
import { Badge } from './Badge';

interface RecoveryPreviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  preview: RecoveryPreviewResponse | null;
  loading: boolean;
  onProceed?: () => void;
  showProceedButton?: boolean;
}

export const RecoveryPreviewModal: React.FC<RecoveryPreviewModalProps> = ({
  isOpen,
  onClose,
  preview,
  loading,
  onProceed,
  showProceedButton = false,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-[#0f172a] border border-slate-700/80 rounded-2xl max-w-3xl w-full p-6 space-y-5 shadow-2xl my-8">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-cyan-500/10 text-cyan-400">
              <Shield className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                Recovery Intelligence & Impact Preview
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 uppercase">
                  Dry-Run Evaluation
                </span>
              </h3>
              <p className="text-xs text-slate-400 font-mono mt-0.5">
                Authentic safety gate pre-flight check without mutating Docker state
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
          >
            ✕
          </button>
        </div>

        {loading ? (
          <div className="py-12 flex flex-col items-center justify-center text-slate-400 text-xs font-mono gap-3">
            <Activity className="w-6 h-6 animate-spin text-cyan-400" />
            Evaluating pre-flight safety gates, policies, and blast radius...
          </div>
        ) : preview ? (
          <div className="space-y-5 font-mono text-xs">
            {/* Verdict Banner */}
            <div
              className={`p-4 rounded-xl border flex items-start gap-3 ${
                preview.can_execute
                  ? 'bg-emerald-950/20 border-emerald-500/40 text-emerald-300'
                  : 'bg-rose-950/20 border-rose-500/40 text-rose-300'
              }`}
            >
              {preview.can_execute ? (
                <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
              ) : (
                <ShieldAlert className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
              )}
              <div className="space-y-1">
                <div className="font-bold font-sans text-sm">
                  {preview.can_execute
                    ? 'Recovery Action Approved & Safe to Execute'
                    : 'Recovery Action Blocked by Pre-Flight Safeguards'}
                </div>
                <p className="text-[11px] leading-relaxed opacity-90">{preview.explanation}</p>
              </div>
            </div>

            {/* Target & Execution Metrics Grid */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div className="text-slate-400 text-[10px]">Target Container:</div>
                <div className="font-bold text-white truncate mt-0.5">{preview.target_container}</div>
                <div className="text-[10px] text-slate-400 mt-1">ID: {preview.container_id || 'N/A'}</div>
              </div>

              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div className="text-slate-400 text-[10px]">Proposed Action:</div>
                <div className="font-bold text-cyan-300 truncate mt-0.5">{preview.proposed_recovery_action}</div>
                <div className="text-[10px] text-slate-400 mt-1">Policy: {preview.policy_name || 'Allowlist'}</div>
              </div>

              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div className="text-slate-400 text-[10px]">Estimated Downtime:</div>
                <div className="font-bold text-amber-300 truncate mt-0.5">{preview.potential_downtime}</div>
                <div className="text-[10px] text-slate-400 mt-1">Sustained 3-sample verify</div>
              </div>

              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div className="text-slate-400 text-[10px]">Cooldown Status:</div>
                <div className="font-bold mt-0.5">
                  <Badge variant={preview.cooldown_eligibility.eligible ? 'success' : 'danger'}>
                    {preview.cooldown_eligibility.eligible ? 'ELIGIBLE' : 'COOLDOWN'}
                  </Badge>
                </div>
                <div className="text-[10px] text-slate-400 mt-1">
                  {preview.cooldown_eligibility.attempts_used}/{preview.cooldown_eligibility.max_attempts} attempts used
                </div>
              </div>
            </div>

            {/* Pre-flight Safety Checks Checklist */}
            <div className="space-y-2">
              <div className="text-slate-300 font-semibold text-xs flex items-center justify-between">
                <span>Pre-Flight Safety Gates:</span>
                <span className="text-[10px] text-slate-400">
                  {preview.safety_checks.filter((c) => c.status === 'passed').length}/{preview.safety_checks.length} Passed
                </span>
              </div>
              <div className="space-y-1.5 bg-slate-950/40 border border-slate-800/80 rounded-xl p-3">
                {preview.safety_checks.map((check, idx) => (
                  <div key={idx} className="flex items-start justify-between gap-3 py-1 border-b border-slate-800/40 last:border-b-0">
                    <div className="flex items-start gap-2">
                      {check.status === 'passed' ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                      ) : check.status === 'warning' ? (
                        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                      ) : (
                        <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                      )}
                      <div>
                        <span className="font-medium text-slate-200">{check.name}: </span>
                        <span className="text-slate-400 text-[11px]">{check.details}</span>
                      </div>
                    </div>
                    <Badge variant={check.status === 'passed' ? 'success' : check.status === 'warning' ? 'warning' : 'danger'}>
                      {check.status.toUpperCase()}
                    </Badge>
                  </div>
                ))}
              </div>
            </div>

            {/* Blast Radius Assessment */}
            <div className="space-y-2">
              <div className="text-slate-300 font-semibold text-xs flex items-center justify-between">
                <span>Blast Radius & Dependency Scope:</span>
                <Badge
                  variant={
                    preview.blast_radius.risk_level === 'LOW'
                      ? 'success'
                      : preview.blast_radius.risk_level === 'MEDIUM'
                      ? 'warning'
                      : 'danger'
                  }
                >
                  RISK: {preview.blast_radius.risk_level}
                </Badge>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800 space-y-1">
                  <div className="text-[10px] text-slate-400 font-bold">Direct Dependents ({preview.blast_radius.direct_dependents.length})</div>
                  {preview.blast_radius.direct_dependents.length > 0 ? (
                    preview.blast_radius.direct_dependents.map((d, i) => (
                      <div key={i} className="text-[11px] text-amber-300">
                        • {d.name} <span className="text-[10px] text-slate-400">({d.impact})</span>
                      </div>
                    ))
                  ) : (
                    <div className="text-[10px] text-slate-500">None declared</div>
                  )}
                </div>

                <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800 space-y-1">
                  <div className="text-[10px] text-slate-400 font-bold">Same Compose Project ({preview.blast_radius.project_peers.length})</div>
                  {preview.blast_radius.project_peers.length > 0 ? (
                    preview.blast_radius.project_peers.map((p, i) => (
                      <div key={i} className="text-[11px] text-cyan-300">
                        • {p.name}
                      </div>
                    ))
                  ) : (
                    <div className="text-[10px] text-slate-500">Isolated service</div>
                  )}
                </div>

                <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800 space-y-1">
                  <div className="text-[10px] text-slate-400 font-bold flex items-center gap-1">
                    <Lock className="w-3 h-3 text-emerald-400" />
                    Critical Core Data Stores
                  </div>
                  <div className="text-[10px] text-emerald-400/90 leading-relaxed">
                    ridenow-postgres & ridenow-redis isolated in separate project. Zero downtime impact.
                  </div>
                </div>
              </div>
            </div>

            {/* Expected Service Impact Notice */}
            <div className="p-3 rounded-xl bg-slate-950/40 border border-slate-800 text-[11px] text-slate-400">
              <strong className="text-slate-300">Expected Impact: </strong>
              {preview.expected_service_impact}
            </div>
          </div>
        ) : (
          <div className="py-8 text-center text-slate-500 text-xs font-mono">
            Could not generate preview for this approval request.
          </div>
        )}

        {/* Footer Actions */}
        <div className="flex items-center justify-between pt-4 border-t border-slate-800">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-mono font-medium transition-colors cursor-pointer"
          >
            Close Preview
          </button>

          {showProceedButton && onProceed && preview?.can_execute && (
            <button
              onClick={() => {
                onClose();
                onProceed();
              }}
              className="px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-mono font-bold transition-colors cursor-pointer flex items-center gap-1.5"
            >
              <Zap className="w-3.5 h-3.5" />
              Proceed to Execute Recovery
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
