import React, { useEffect, useState, useMemo } from 'react';
import {
  History,
  CheckCircle2,
  XCircle,
  Clock,
  Search,
  Filter,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  AlertOctagon,
} from 'lucide-react';
import { getRecoveryResults } from '../services/api';
import { RecoveryResult } from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';

export const RecoveryHistory: React.FC = () => {
  const { refreshKey } = useConnection();
  const [results, setResults] = useState<RecoveryResult[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [limit] = useState<number>(20);
  const [offset, setOffset] = useState<number>(0);

  const [containerFilter, setContainerFilter] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    let mounted = true;
    setLoading(true);

    const params: any = { limit, offset };
    if (containerFilter) params.container_name = containerFilter;
    if (statusFilter !== 'all') params.status = statusFilter;

    getRecoveryResults(params)
      .then((res) => {
        if (mounted) {
          setResults(res.results || []);
          setTotal(res.total || 0);
          setLoading(false);
        }
      })
      .catch((err) => {
        console.error('Failed to load recovery results', err);
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [offset, containerFilter, statusFilter, refreshKey]);

  const handleNextPage = () => {
    if (offset + limit < total) {
      setOffset(offset + limit);
    }
  };

  const handlePrevPage = () => {
    if (offset > 0) {
      setOffset(Math.max(0, offset - limit));
    }
  };

  return (
    <div className="space-y-6">
      {/* Search and Filters */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4 rounded-xl bg-slate-900/60 border border-slate-800/80">
        <div className="relative flex-1 w-full sm:max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Filter by container name..."
            value={containerFilter}
            onChange={(e) => {
              setContainerFilter(e.target.value);
              setOffset(0);
            }}
            className="w-full pl-9 pr-4 py-2 rounded-lg bg-slate-800/60 border border-slate-700/60 text-slate-200 placeholder-slate-400 text-xs focus:outline-none focus:border-cyan-500/60 font-mono transition-all"
          />
        </div>

        <div className="flex items-center gap-2">
          {(['all', 'succeeded', 'failed', 'started'] as const).map((st) => (
            <button
              key={st}
              onClick={() => {
                setStatusFilter(st);
                setOffset(0);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-mono capitalize transition-all cursor-pointer ${
                statusFilter === st
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                  : 'bg-slate-800/40 text-slate-400 hover:text-slate-200 border border-slate-800'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* Results Table */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
        <div className="p-4 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <History className="w-4 h-4 text-cyan-400" />
              Recovery Execution Log
            </h3>
            <p className="text-xs text-slate-400 font-mono">
              Historical record of all container remediation attempts and outcomes
            </p>
          </div>
          <span className="text-xs font-mono text-slate-400">
            Total records: {total}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/40 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
              <tr>
                <th className="px-6 py-3.5">Result ID</th>
                <th className="px-6 py-3.5">Approval / Incident</th>
                <th className="px-6 py-3.5">Target Container</th>
                <th className="px-6 py-3.5">Action</th>
                <th className="px-6 py-3.5">Status</th>
                <th className="px-6 py-3.5">Health Check</th>
                <th className="px-6 py-3.5">Duration</th>
                <th className="px-6 py-3.5">Executed At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {results.map((res) => (
                <tr key={res.id} className="hover:bg-slate-800/30 transition-colors">
                  <td className="px-6 py-4 font-bold text-slate-200">#{res.id}</td>

                  <td className="px-6 py-4">
                    <div className="text-cyan-400">Appr #{res.approval_request_id}</div>
                    <div className="text-[10px] text-slate-400">Inc #{res.incident_id}</div>
                  </td>

                  <td className="px-6 py-4 font-semibold text-slate-100 font-sans">
                    {res.container_name}
                  </td>

                  <td className="px-6 py-4 text-slate-300">{res.action}</td>

                  <td className="px-6 py-4">
                    <Badge
                      variant={
                        res.status === 'succeeded'
                          ? 'success'
                          : res.status === 'failed'
                          ? 'danger'
                          : 'warning'
                      }
                    >
                      {res.status.toUpperCase()}
                    </Badge>
                    {res.error_message && (
                      <div className="text-[10px] text-rose-400 mt-1 max-w-xs truncate" title={res.error_message}>
                        {res.error_message}
                      </div>
                    )}
                  </td>

                  <td className="px-6 py-4 text-[11px]">
                    <div className="text-slate-400">
                      Before: <strong className="text-slate-200">{res.health_before || 'unknown'}</strong>
                    </div>
                    <div className="text-slate-400">
                      After:{' '}
                      <strong
                        className={
                          res.health_after === 'healthy' ? 'text-emerald-400' : 'text-rose-400'
                        }
                      >
                        {res.health_after || 'unknown'}
                      </strong>
                    </div>
                  </td>

                  <td className="px-6 py-4 font-bold text-cyan-300">
                    {res.duration_seconds !== null && res.duration_seconds !== undefined
                      ? `${res.duration_seconds.toFixed(2)}s`
                      : '-'}
                  </td>

                  <td className="px-6 py-4 text-slate-400 text-[11px]">
                    <div>Start: {new Date(res.started_at).toLocaleTimeString()}</div>
                    {res.completed_at && (
                      <div>End: {new Date(res.completed_at).toLocaleTimeString()}</div>
                    )}
                  </td>
                </tr>
              ))}
              {results.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-slate-500 font-mono text-xs">
                    No recovery results match criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <div className="p-4 bg-slate-950/60 border-t border-slate-800 flex items-center justify-between text-xs font-mono text-slate-400">
          <div>
            Showing {Math.min(offset + 1, total)} to {Math.min(offset + limit, total)} of {total} results
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handlePrevPage}
              disabled={offset === 0}
              className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white disabled:opacity-40 cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Previous
            </button>
            <button
              onClick={handleNextPage}
              disabled={offset + limit >= total}
              className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white disabled:opacity-40 cursor-pointer"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
