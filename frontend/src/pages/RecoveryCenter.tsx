import React, { useEffect, useState, useMemo } from 'react';
import {
  ShieldAlert,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  Play,
  Clock,
  Lock,
  AlertTriangle,
  RotateCcw,
  Activity,
  Layers,
  Terminal,
  Shield,
  Eye,
} from 'lucide-react';
import { getApprovals, decideApproval, executeApproval, getRecoveryPreview } from '../services/api';
import { ApprovalRequest, RecoveryPreviewResponse } from '../types';
import { Badge } from '../components/common/Badge';
import { ConfirmModal } from '../components/common/ConfirmModal';
import { RecoveryPreviewModal } from '../components/common/RecoveryPreviewModal';
import { useConnection } from '../context/ConnectionContext';
import { useToast } from '../context/ToastContext';

export const RecoveryCenter: React.FC = () => {
  const { refreshKey, triggerRefresh } = useConnection();
  const { addToast } = useToast();

  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [activeTab, setActiveTab] = useState<'pending' | 'approved' | 'all'>('pending');
  const [loading, setLoading] = useState<boolean>(true);

  // Decision Modal State
  const [decisionModal, setDecisionModal] = useState<{
    isOpen: boolean;
    approval: ApprovalRequest | null;
    decision: 'approved' | 'rejected';
  }>({ isOpen: false, approval: null, decision: 'approved' });
  const [decisionReason, setDecisionReason] = useState<string>('');

  // Execution Modal State
  const [executingApproval, setExecutingApproval] = useState<ApprovalRequest | null>(null);
  const [isExecuting, setIsExecuting] = useState<boolean>(false);
  const [executionResult, setExecutionResult] = useState<any | null>(null);

  // Recovery Preview Modal State
  const [previewModal, setPreviewModal] = useState<{
    isOpen: boolean;
    approval: ApprovalRequest | null;
    previewData: RecoveryPreviewResponse | null;
    loading: boolean;
    canProceedToExecute: boolean;
  }>({
    isOpen: false,
    approval: null,
    previewData: null,
    loading: false,
    canProceedToExecute: false,
  });

  const handleOpenPreview = async (approval: ApprovalRequest, forExecution: boolean = false) => {
    setPreviewModal({
      isOpen: true,
      approval,
      previewData: null,
      loading: true,
      canProceedToExecute: forExecution,
    });
    try {
      const data = await getRecoveryPreview(approval.id);
      setPreviewModal((prev) => ({
        ...prev,
        previewData: data,
        loading: false,
      }));
    } catch (err: any) {
      console.error('Failed to load recovery preview', err);
      addToast('error', 'Preview Error', err.response?.data?.detail || err.message || 'Failed to fetch preview');
      setPreviewModal((prev) => ({ ...prev, loading: false }));
    }
  };

  useEffect(() => {
    let mounted = true;
    getApprovals('all', 100)
      .then((res) => {
        if (mounted) {
          setApprovals(res.approvals || []);
          setLoading(false);
        }
      })
      .catch((err) => {
        console.error('Failed to load approvals', err);
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [refreshKey]);

  const pendingList = useMemo(() => approvals.filter((a) => a.status === 'pending'), [approvals]);
  const approvedList = useMemo(() => approvals.filter((a) => a.status === 'approved'), [approvals]);

  const handleOpenDecision = (approval: ApprovalRequest, decision: 'approved' | 'rejected') => {
    setDecisionReason(decision === 'approved' ? 'Approved by SRE Operator after incident verification' : '');
    setDecisionModal({ isOpen: true, approval, decision });
  };

  const handleConfirmDecision = async () => {
    if (!decisionModal.approval) return;
    try {
      await decideApproval(
        decisionModal.approval.id,
        decisionModal.decision,
        decisionReason || `${decisionModal.decision.toUpperCase()} by operator`
      );
      addToast(
        decisionModal.decision === 'approved' ? 'success' : 'warning',
        `Approval Request #${decisionModal.approval.id} ${decisionModal.decision.toUpperCase()}`,
        `Container ${decisionModal.approval.container_name}`
      );
      setDecisionModal({ isOpen: false, approval: null, decision: 'approved' });
      triggerRefresh();
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Decision failed';
      addToast('error', 'Decision Failed', msg);
    }
  };

  const handleExecute = async () => {
    if (!executingApproval) return;
    setIsExecuting(true);
    setExecutionResult(null);
    try {
      const res = await executeApproval(executingApproval.id);
      setExecutionResult(res);
      addToast(
        res.status === 'succeeded' ? 'success' : 'error',
        `Recovery ${res.status.toUpperCase()}`,
        res.message || `Container ${res.container_name} restart completed`
      );
      triggerRefresh();
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Recovery execution failed';
      setExecutionResult({
        status: 'failed',
        message: msg,
      });
      addToast('error', 'Execution Error', msg);
    } finally {
      setIsExecuting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Safeguards Callout Banner */}
      <div className="p-5 rounded-2xl bg-gradient-to-r from-cyan-950/40 via-slate-900/60 to-slate-900/60 border border-cyan-500/30 flex items-start gap-4">
        <div className="p-2.5 rounded-xl bg-cyan-500/20 text-cyan-400 shrink-0 mt-0.5">
          <Lock className="w-5 h-5" />
        </div>
        <div className="text-xs space-y-1">
          <div className="font-semibold text-white text-sm">
            AutoHeal Enterprise Safety Engine Active
          </div>
          <p className="text-slate-300 leading-relaxed font-sans">
            Every recovery is governed by <strong>atomic single-use approvals</strong>, database-enforced container locks (with lease timeout), cooldown rate limiting, and automated post-restart HTTP/Docker health verification. Re-execution of completed approvals is strictly rejected (HTTP 409).
          </p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-3 border-b border-slate-800 pb-3">
        <button
          onClick={() => setActiveTab('pending')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono transition-all cursor-pointer ${
            activeTab === 'pending'
              ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Clock className="w-3.5 h-3.5" />
          Pending Human Decision ({pendingList.length})
        </button>

        <button
          onClick={() => setActiveTab('approved')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono transition-all cursor-pointer ${
            activeTab === 'approved'
              ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Play className="w-3.5 h-3.5" />
          Ready to Execute ({approvedList.length})
        </button>

        <button
          onClick={() => setActiveTab('all')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono transition-all cursor-pointer ${
            activeTab === 'all'
              ? 'bg-slate-800 text-slate-200 border border-slate-700'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Layers className="w-3.5 h-3.5" />
          All Approvals ({approvals.length})
        </button>
      </div>

      {/* Execution Feedback Banner if just executed */}
      {executionResult && (
        <div
          className={`p-5 rounded-2xl border ${
            executionResult.status === 'succeeded'
              ? 'bg-emerald-950/30 border-emerald-500/40 text-emerald-200'
              : 'bg-rose-950/30 border-rose-500/40 text-rose-200'
          } space-y-2`}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-bold text-sm">
              {executionResult.status === 'succeeded' ? (
                <CheckCircle2 className="w-5 h-5 text-emerald-400" />
              ) : (
                <XCircle className="w-5 h-5 text-rose-400" />
              )}
              Recovery Result: {executionResult.status.toUpperCase()}
            </div>
            <button
              onClick={() => setExecutionResult(null)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Dismiss
            </button>
          </div>
          <p className="text-xs font-mono">{executionResult.message}</p>
          {executionResult.health_before && (
            <div className="text-xs font-mono flex gap-4 pt-1">
              <span>Health Before: <strong>{executionResult.health_before}</strong></span>
              <span>Health After: <strong>{executionResult.health_after}</strong></span>
            </div>
          )}
        </div>
      )}

      {/* Pending Human Decision Tab */}
      {activeTab === 'pending' && (
        <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
          <div className="p-4 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-white">Pending Approval Requests</h3>
              <p className="text-xs text-slate-400 font-mono">
                Decide whether to authorize the suggested recovery action for each incident
              </p>
            </div>
            <span className="text-xs font-mono px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30">
              {pendingList.length} Awaiting Gate
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-950/40 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
                <tr>
                  <th className="px-6 py-3.5">Approval ID</th>
                  <th className="px-6 py-3.5">Incident ID</th>
                  <th className="px-6 py-3.5">Target Container</th>
                  <th className="px-6 py-3.5">Proposed Action</th>
                  <th className="px-6 py-3.5">Requested At</th>
                  <th className="px-6 py-3.5 text-right">Human Decision</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {pendingList.map((req) => (
                  <tr key={req.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="px-6 py-4 font-bold text-slate-200">#{req.id}</td>
                    <td className="px-6 py-4 text-cyan-400">Incident #{req.incident_id}</td>
                    <td className="px-6 py-4 font-semibold text-slate-100 font-sans">
                      {req.container_name}
                    </td>
                    <td className="px-6 py-4">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                        {req.action}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-400 text-[11px]">
                      {new Date(req.requested_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => handleOpenPreview(req, false)}
                          className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-300 border border-slate-700 text-xs font-medium cursor-pointer transition-colors flex items-center gap-1"
                          title="Dry-run safety & impact preview"
                        >
                          <Shield className="w-3.5 h-3.5" />
                          Preview
                        </button>
                        <button
                          onClick={() => handleOpenDecision(req, 'approved')}
                          className="px-3 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/40 text-xs font-medium cursor-pointer transition-colors"
                        >
                          Approve
                        </button>
                        <button
                          onClick={() => handleOpenDecision(req, 'rejected')}
                          className="px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 border border-rose-500/40 text-xs font-medium cursor-pointer transition-colors"
                        >
                          Reject
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {pendingList.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-slate-500 font-mono text-xs">
                      No pending approval requests. All incident gates are clear.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Ready to Execute Tab */}
      {activeTab === 'approved' && (
        <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
          <div className="p-4 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-white">Approved Requests Ready For Safe Execution</h3>
              <p className="text-xs text-slate-400 font-mono">
                Click Execute to acquire container lock, restart container, and verify application health
              </p>
            </div>
            <span className="text-xs font-mono px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
              {approvedList.length} Approved
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-950/40 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
                <tr>
                  <th className="px-6 py-3.5">Approval ID</th>
                  <th className="px-6 py-3.5">Target Container</th>
                  <th className="px-6 py-3.5">Action</th>
                  <th className="px-6 py-3.5">Decided By</th>
                  <th className="px-6 py-3.5">Decision Reason</th>
                  <th className="px-6 py-3.5 text-right">Single-Use Execution</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {approvedList.map((req) => (
                  <tr key={req.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="px-6 py-4 font-bold text-slate-200">#{req.id}</td>
                    <td className="px-6 py-4 font-semibold text-slate-100 font-sans">
                      {req.container_name}
                    </td>
                    <td className="px-6 py-4 text-cyan-300">{req.action}</td>
                    <td className="px-6 py-4 text-slate-300">{req.decided_by || 'SRE Operator'}</td>
                    <td className="px-6 py-4 text-slate-400 text-[11px] truncate max-w-xs">
                      {req.decision_reason || 'Approved'}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => handleOpenPreview(req, true)}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-300 border border-slate-700 font-medium text-xs cursor-pointer transition-colors"
                          title="Dry-run safety & impact preview"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          Impact Preview
                        </button>
                        <button
                          onClick={() => handleOpenPreview(req, true)}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-600 hover:to-blue-700 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20 cursor-pointer transition-all"
                        >
                          <Play className="w-3.5 h-3.5 fill-current" />
                          Execute Recovery
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {approvedList.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-slate-500 font-mono text-xs">
                      No approved requests awaiting execution. Approve requests in the Pending tab first.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* All Approvals History Tab */}
      {activeTab === 'all' && (
        <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-950/60 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
                <tr>
                  <th className="px-6 py-3.5">ID</th>
                  <th className="px-6 py-3.5">Incident</th>
                  <th className="px-6 py-3.5">Container</th>
                  <th className="px-6 py-3.5">Action</th>
                  <th className="px-6 py-3.5">Status</th>
                  <th className="px-6 py-3.5">Requested At</th>
                  <th className="px-6 py-3.5">Decided At / By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {approvals.map((req) => (
                  <tr key={req.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="px-6 py-4 font-bold text-slate-300">#{req.id}</td>
                    <td className="px-6 py-4 text-cyan-400">#{req.incident_id}</td>
                    <td className="px-6 py-4 font-sans font-semibold text-slate-200">
                      {req.container_name}
                    </td>
                    <td className="px-6 py-4 text-slate-300">{req.action}</td>
                    <td className="px-6 py-4">
                      <Badge
                        variant={
                          req.status === 'executed'
                            ? 'success'
                            : req.status === 'approved'
                            ? 'info'
                            : req.status === 'rejected' || req.status === 'failed'
                            ? 'danger'
                            : 'warning'
                        }
                      >
                        {req.status.toUpperCase()}
                      </Badge>
                    </td>
                    <td className="px-6 py-4 text-slate-400 text-[11px]">
                      {new Date(req.requested_at).toLocaleTimeString()}
                    </td>
                    <td className="px-6 py-4 text-slate-400 text-[11px]">
                      {req.decided_at ? `${new Date(req.decided_at).toLocaleTimeString()} (${req.decided_by})` : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Decision Modal */}
      {decisionModal.isOpen && decisionModal.approval && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0f172a] border border-slate-700 rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-cyan-400" />
              {decisionModal.decision === 'approved' ? 'Authorize Recovery' : 'Reject Recovery'}
            </h3>

            <p className="text-xs text-slate-300">
              Target: <strong className="text-cyan-300">{decisionModal.approval.container_name}</strong>
              <br />
              Action: <strong className="text-white">{decisionModal.approval.action}</strong>
            </p>

            <div>
              <label className="text-xs text-slate-400 font-mono block mb-1">
                Reason / SRE Audit Notes:
              </label>
              <textarea
                value={decisionReason}
                onChange={(e) => setDecisionReason(e.target.value)}
                placeholder="Explain the justification for this decision..."
                rows={3}
                className="w-full p-2.5 rounded-xl bg-slate-800/80 border border-slate-700 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
              />
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                onClick={() => setDecisionModal({ isOpen: false, approval: null, decision: 'approved' })}
                className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs hover:bg-slate-700"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmDecision}
                className={`px-4 py-1.5 rounded-lg text-xs font-semibold ${
                  decisionModal.decision === 'approved'
                    ? 'bg-emerald-500 hover:bg-emerald-600 text-slate-950'
                    : 'bg-rose-500 hover:bg-rose-600 text-white'
                }`}
              >
                Confirm {decisionModal.decision.toUpperCase()}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Safe Execution Confirmation Modal */}
      {executingApproval && (
        <ConfirmModal
          isOpen={true}
          title={`Execute Recovery on ${executingApproval.container_name}`}
          message={`This will trigger an atomic conditional lock on ${executingApproval.container_name}, execute a controlled container restart, and run post-restart health checks. Approval #${executingApproval.id} will be permanently transitioned to 'executing' and cannot be re-run.`}
          confirmText={isExecuting ? 'Executing Restart...' : 'Proceed with Recovery'}
          confirmVariant="primary"
          isLoading={isExecuting}
          onConfirm={handleExecute}
          onClose={() => !isExecuting && setExecutingApproval(null)}
        />
      )}

      {/* Recovery Intelligence & Impact Preview Modal */}
      <RecoveryPreviewModal
        isOpen={previewModal.isOpen}
        onClose={() => setPreviewModal((prev) => ({ ...prev, isOpen: false }))}
        preview={previewModal.previewData}
        loading={previewModal.loading}
        showProceedButton={previewModal.canProceedToExecute && previewModal.approval?.status === 'approved'}
        onProceed={() => {
          if (previewModal.approval) {
            setExecutingApproval(previewModal.approval);
          }
        }}
      />
    </div>
  );
};
