import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Server,
  Activity,
  AlertTriangle,
  Brain,
  ShieldAlert,
  History,
  TrendingUp,
  FileText,
  Sliders,
  Settings,
  ShieldCheck,
  FlaskConical,
  Box,
} from 'lucide-react';

const navItems = [
  { name: 'Overview', to: '/', icon: LayoutDashboard },
  { name: 'Infrastructure', to: '/infrastructure', icon: Server },
  { name: 'Applications', to: '/applications', icon: Box },
  { name: 'Monitoring', to: '/monitoring', icon: Activity },
  { name: 'Incidents', to: '/incidents', icon: AlertTriangle },
  { name: 'AI Diagnosis', to: '/diagnosis', icon: Brain },
  { name: 'Recovery Center', to: '/recovery-center', icon: ShieldAlert },
  { name: 'Recovery History', to: '/recovery-history', icon: History },
  { name: 'Analytics', to: '/analytics', icon: TrendingUp },
  { name: 'Audit Logs', to: '/audit-logs', icon: FileText },
  { name: 'Policies', to: '/policies', icon: Sliders },
  { name: 'Demo Lab', to: '/demo-lab', icon: FlaskConical },
  { name: 'Settings', to: '/settings', icon: Settings },
];

export const Sidebar: React.FC = () => {
  return (
    <aside className="w-64 bg-[#080c14] border-r border-slate-800/80 flex flex-col shrink-0 min-h-screen select-none">
      {/* Brand Header */}
      <div className="h-16 flex items-center gap-3 px-6 border-b border-slate-800/80">
        <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-cyan-600 to-blue-500 flex items-center justify-center shadow-lg shadow-cyan-500/20">
          <ShieldCheck className="w-5 h-5 text-white" />
        </div>
        <div>
          <div className="text-lg font-bold tracking-tight text-white flex items-center gap-1.5">
            Auto<span className="text-cyan-400">Heal</span>
            <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-cyan-500/10 text-cyan-300 border border-cyan-500/20">
              SRE
            </span>
          </div>
          <div className="text-[11px] text-slate-400 font-mono tracking-wider">
            Autonomous Self-Healing
          </div>
        </div>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        <div className="px-3 pb-2 text-[11px] font-semibold text-slate-400 uppercase tracking-wider font-mono">
          Operations
        </div>
        {navItems.slice(0, 5).map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-200 group ${
                  isActive
                    ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 shadow-sm shadow-cyan-500/10'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
                }`
              }
            >
              <Icon className="w-4 h-4 transition-transform group-hover:scale-110" />
              <span>{item.name}</span>
            </NavLink>
          );
        })}

        <div className="px-3 pt-5 pb-2 text-[11px] font-semibold text-slate-400 uppercase tracking-wider font-mono">
          Remediation & Governance
        </div>
        {navItems.slice(5).map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-200 group ${
                  isActive
                    ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 shadow-sm shadow-cyan-500/10'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
                }`
              }
            >
              <Icon className="w-4 h-4 transition-transform group-hover:scale-110" />
              <span>{item.name}</span>
            </NavLink>
          );
        })}
      </nav>

      {/* Engine Status Footer */}
      <div className="p-4 border-t border-slate-800/80 bg-slate-900/30">
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-400">Control Plane</span>
          <span className="inline-flex items-center gap-1.5 text-emerald-400 font-mono text-[11px]">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            Online v0.2.0
          </span>
        </div>
      </div>
    </aside>
  );
};
