import React from 'react';

export type BadgeVariant =
  | 'success'
  | 'warning'
  | 'danger'
  | 'info'
  | 'neutral'
  | 'solid'
  | 'subtle'
  | 'outline';

interface BadgeProps {
  status?: string;
  variant?: BadgeVariant;
  size?: 'sm' | 'md';
  className?: string;
  children?: React.ReactNode;
}

export const Badge: React.FC<BadgeProps> = ({
  status,
  variant = 'neutral',
  size = 'md',
  className = '',
  children,
}) => {
  const label = children !== undefined ? children : status;
  const str = String(label || '').toLowerCase();

  let colorClasses = 'bg-slate-800 text-slate-300 border-slate-700';

  if (
    variant === 'success' ||
    ['running', 'healthy', 'succeeded', 'resolved', 'approved', 'executed', 'true'].includes(str)
  ) {
    colorClasses = 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30';
  } else if (
    variant === 'danger' ||
    ['critical', 'danger', 'failed', 'rejected', 'error'].includes(str)
  ) {
    colorClasses = 'bg-rose-500/10 text-rose-400 border-rose-500/30';
  } else if (
    variant === 'warning' ||
    ['warning', 'pending', 'started', 'executing', 'healing'].includes(str)
  ) {
    colorClasses = 'bg-amber-500/10 text-amber-400 border-amber-500/30';
  } else if (
    variant === 'info' ||
    ['open', 'unreachable', 'recovering'].includes(str)
  ) {
    colorClasses = 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30';
  } else if (['not_running', 'exited', 'stopped'].includes(str)) {
    colorClasses = 'bg-slate-800/80 text-slate-400 border-slate-700';
  }

  const sizeClasses = size === 'sm' ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-1 text-xs';

  return (
    <span
      className={`inline-flex items-center gap-1.5 font-medium rounded-md border tracking-wide font-mono ${sizeClasses} ${colorClasses} ${className}`}
    >
      <span className="w-1.5 h-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  );
};
