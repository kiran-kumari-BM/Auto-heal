import React, { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { RefreshCw, Activity, CheckCircle, WifiOff, Shield, LogOut } from 'lucide-react';
import { useConnection } from '../../context/ConnectionContext';
import { useAuth } from '../../context/AuthContext';

const routeTitles: Record<string, { title: string; subtitle: string }> = {
  '/': { title: 'Fleet Overview', subtitle: 'Live infrastructure health and system vitals' },
  '/infrastructure': { title: 'Docker Infrastructure', subtitle: 'Discovered containers, service topologies, and runtime status' },
  '/applications': { title: 'Application Enrollment & OTLP', subtitle: 'Register apps, manage scoped ingestion tokens, and configure OpenTelemetry Collectors' },
  '/monitoring': { title: 'Telemetry & Metrics', subtitle: 'High-resolution CPU, memory, network, and disk I/O metrics' },
  '/incidents': { title: 'Incident Management', subtitle: 'Active anomalies, threshold violations, and resolution history' },
  '/diagnosis': { title: 'AI Root Cause Diagnosis', subtitle: 'Automated diagnostic engine and evidence analysis' },
  '/recovery-center': { title: 'Remediation & Recovery', subtitle: 'Approval-gated single-use safe container recovery' },
  '/recovery-history': { title: 'Recovery Execution History', subtitle: 'Past recovery executions, pre/post health verification, and durations' },
  '/analytics': { title: 'Recovery Analytics & MTTR', subtitle: 'Mean time to recovery, success rates, and fleet resilience metrics' },
  '/audit-logs': { title: 'System Audit Trail', subtitle: 'Append-only immutable record of all operational actions and state transitions' },
  '/policies': { title: 'Self-Healing Policies', subtitle: 'Automated remediation rules, attempt budgets, and cooldown constraints' },
  '/demo-lab': { title: 'Demo Lab & Fault Injection', subtitle: 'Bounded simulation environment for live hackathon demonstration' },
  '/settings': { title: 'System Settings', subtitle: 'Control plane configuration, backend diagnostics, and threshold presets' },
};

export const Header: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { isConnected, latencyMs, lastChecked, triggerRefresh, checkStatus } = useConnection();
  const { user, logout } = useAuth();
  const [isRefreshing, setIsRefreshing] = useState(false);

  const currentRoute = routeTitles[location.pathname] || {
    title: 'AutoHeal Control Plane',
    subtitle: 'Autonomous SRE & Self-Healing Platform',
  };

  const handleManualRefresh = async () => {
    setIsRefreshing(true);
    triggerRefresh();
    await checkStatus();
    setTimeout(() => setIsRefreshing(false), 600);
  };

  return (
    <header className="h-16 bg-[#080c14]/90 backdrop-blur-md border-b border-slate-800/80 px-8 flex items-center justify-between sticky top-0 z-30">
      {/* Route Title & Subtitle */}
      <div>
        <h1 className="text-base font-semibold text-white tracking-tight flex items-center gap-2">
          {currentRoute.title}
        </h1>
        <p className="text-xs text-slate-400 font-mono hidden sm:block">
          {currentRoute.subtitle}
        </p>
      </div>

      {/* Right Controls: Connectivity, Refresh, Operator */}
      <div className="flex items-center gap-4">
        {/* Backend Connection Status */}
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-900/60 border border-slate-800 text-xs">
          {isConnected ? (
            <>
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              <span className="text-slate-300 font-mono text-[11px]">Backend Live</span>
              {latencyMs !== null && (
                <span className="text-slate-400 font-mono text-[10px]">
                  ({latencyMs}ms)
                </span>
              )}
            </>
          ) : (
            <>
              <span className="w-2 h-2 rounded-full bg-rose-500" />
              <span className="text-rose-400 font-mono text-[11px] flex items-center gap-1">
                <WifiOff className="w-3 h-3" /> Disconnected
              </span>
            </>
          )}
        </div>

        {/* Refresh Button */}
        <button
          onClick={handleManualRefresh}
          disabled={isRefreshing}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/60 hover:bg-slate-800 border border-slate-700/60 text-slate-300 hover:text-white text-xs transition-all duration-200 cursor-pointer disabled:opacity-50"
          title="Refresh All Data"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin text-cyan-400' : ''}`} />
          <span className="font-mono text-[11px] hidden md:inline">Sync</span>
        </button>

        {/* Operator / Company Badge */}
        <div className="flex items-center gap-2.5 pl-2 border-l border-slate-800">
          <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-cyan-600/40 to-blue-600/40 border border-cyan-500/30 flex items-center justify-center text-cyan-300 font-semibold text-xs shadow-inner">
            <Shield className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="hidden lg:block text-left">
            <div className="text-xs font-medium text-slate-200 leading-tight">
              {user?.company_name || 'SRE Admin'}
            </div>
            <div className="text-[10px] text-cyan-400/80 font-mono">
              {user?.email || 'Autonomous Mode'}
            </div>
          </div>
          {user && (
            <button
              onClick={() => {
                logout();
                navigate('/login');
              }}
              className="ml-1 p-1.5 rounded-lg bg-slate-800/60 hover:bg-rose-500/20 text-slate-400 hover:text-rose-300 border border-slate-700/60 transition-colors cursor-pointer"
              title="Sign Out"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
