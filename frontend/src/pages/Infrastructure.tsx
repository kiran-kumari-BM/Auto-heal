import React, { useEffect, useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Server,
  Search,
  CheckCircle,
  XCircle,
  Copy,
  ExternalLink,
  Activity,
  Cpu,
  HardDrive,
  RefreshCw,
  Network,
  Clock,
  Layers,
} from 'lucide-react';
import { getContainers, getTelemetrySnapshot } from '../services/api';
import { Container, TelemetryMetric } from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';
import { useToast } from '../context/ToastContext';

export const Infrastructure: React.FC = () => {
  const navigate = useNavigate();
  const { refreshKey } = useConnection();
  const { addToast } = useToast();
  const [containers, setContainers] = useState<Container[]>([]);
  const [telemetry, setTelemetry] = useState<Record<string, TelemetryMetric>>({});
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'running' | 'stopped'>('all');
  const [selectedContainer, setSelectedContainer] = useState<Container | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    const loadData = async () => {
      try {
        const [contRes, telemRes] = await Promise.all([
          getContainers().catch(() => ({ total: 0, containers: [] })),
          getTelemetrySnapshot().catch(() => ({ total: 0, successful: 0, failed: 0, telemetry: [] })),
        ]);

        if (mounted) {
          setContainers(contRes.containers || []);
          const telemMap: Record<string, TelemetryMetric> = {};
          (telemRes.telemetry || []).forEach((t) => {
            telemMap[t.container_name] = t;
            if (t.container_id) telemMap[t.container_id] = t;
          });
          setTelemetry(telemMap);
          setLoading(false);
        }
      } catch (err) {
        console.error('Error fetching infrastructure', err);
        if (mounted) setLoading(false);
      }
    };
    loadData();
  }, [refreshKey]);

  const filteredContainers = useMemo(() => {
    return containers.filter((c) => {
      const matchesSearch =
        c.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        c.id.toLowerCase().includes(searchTerm.toLowerCase()) ||
        (c.image && c.image.toLowerCase().includes(searchTerm.toLowerCase()));

      const matchesStatus =
        statusFilter === 'all'
          ? true
          : statusFilter === 'running'
          ? c.running
          : !c.running;

      return matchesSearch && matchesStatus;
    });
  }, [containers, searchTerm, statusFilter]);

  const copyToClipboard = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    addToast('info', 'Copied to Clipboard', `${label}: ${text}`);
  };

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  const formatDuration = (seconds?: number) => {
    if (!seconds) return '0s';
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    if (h > 0) return `${h}h ${m}m ${s}s`;
    if (m > 0) return `${m}m ${s}s`;
    return `${s}s`;
  };

  const runningCount = containers.filter((c) => c.running).length;
  const stoppedCount = containers.length - runningCount;

  return (
    <div className="space-y-6">
      {/* Fleet Summary Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-400 font-mono">Total Discovered</div>
            <div className="text-2xl font-bold font-mono text-white mt-1">{containers.length}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-400">
            <Server className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-400 font-mono">Running Containers</div>
            <div className="text-2xl font-bold font-mono text-emerald-400 mt-1">{runningCount}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-400">
            <CheckCircle className="w-5 h-5" />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex items-center justify-between">
          <div>
            <div className="text-xs text-slate-400 font-mono">Stopped / Offline</div>
            <div className="text-2xl font-bold font-mono text-slate-400 mt-1">{stoppedCount}</div>
          </div>
          <div className="p-2.5 rounded-xl bg-slate-800 text-slate-400">
            <XCircle className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4 rounded-xl bg-slate-900/60 border border-slate-800/80">
        <div className="relative flex-1 w-full sm:max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search by container name, image, or ID..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg bg-slate-800/60 border border-slate-700/60 text-slate-200 placeholder-slate-400 text-xs focus:outline-none focus:border-cyan-500/60 font-mono transition-all"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          {(['all', 'running', 'stopped'] as const).map((filter) => (
            <button
              key={filter}
              onClick={() => setStatusFilter(filter)}
              className={`px-3 py-1.5 rounded-lg text-xs font-mono capitalize transition-all cursor-pointer ${
                statusFilter === filter
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                  : 'bg-slate-800/40 text-slate-400 hover:text-slate-200 border border-slate-800'
              }`}
            >
              {filter}
            </button>
          ))}
        </div>
      </div>

      {/* Containers Table */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/60 border-b border-slate-800 text-slate-400 font-mono uppercase text-[11px] tracking-wider">
              <tr>
                <th className="px-6 py-3.5">Container</th>
                <th className="px-6 py-3.5">Status</th>
                <th className="px-6 py-3.5">Image</th>
                <th className="px-6 py-3.5">CPU %</th>
                <th className="px-6 py-3.5">Memory</th>
                <th className="px-6 py-3.5">Net Throughput</th>
                <th className="px-6 py-3.5">Uptime</th>
                <th className="px-6 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {filteredContainers.map((container) => {
                const metric = telemetry[container.name] || telemetry[container.id];
                return (
                  <tr
                    key={container.id}
                    className="hover:bg-slate-800/30 transition-colors group cursor-pointer"
                    onClick={() => setSelectedContainer(container)}
                  >
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-200 text-sm font-sans flex items-center gap-2">
                        {container.name}
                        {container.compose_service && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 font-mono">
                            {container.compose_service}
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-slate-400 flex items-center gap-1.5 mt-0.5">
                        <span>{container.id.substring(0, 12)}</span>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            copyToClipboard(container.id, 'Container ID');
                          }}
                          className="opacity-0 group-hover:opacity-100 hover:text-cyan-400 transition-opacity p-0.5"
                          title="Copy Full ID"
                        >
                          <Copy className="w-3 h-3" />
                        </button>
                      </div>
                    </td>

                    <td className="px-6 py-4">
                      <Badge variant={container.running ? 'success' : 'neutral'}>
                        {container.status}
                      </Badge>
                    </td>

                    <td className="px-6 py-4 text-slate-400 truncate max-w-xs">
                      {container.image || 'N/A'}
                    </td>

                    <td className="px-6 py-4 font-mono font-medium">
                      {metric ? (
                        <span
                          className={
                            metric.cpu_percent >= 80
                              ? 'text-rose-400 font-bold'
                              : metric.cpu_percent >= 50
                              ? 'text-amber-400'
                              : 'text-cyan-400'
                          }
                        >
                          {metric.cpu_percent.toFixed(1)}%
                        </span>
                      ) : (
                        <span className="text-slate-500">-</span>
                      )}
                    </td>

                    <td className="px-6 py-4">
                      {metric ? (
                        <div>
                          <div className="text-slate-200 font-medium">
                            {metric.memory_percent.toFixed(1)}%
                          </div>
                          <div className="text-[10px] text-slate-400">
                            {formatBytes(metric.memory_usage_bytes)}
                          </div>
                        </div>
                      ) : (
                        <span className="text-slate-500">-</span>
                      )}
                    </td>

                    <td className="px-6 py-4">
                      {metric ? (
                        <div className="text-[11px]">
                          <span className="text-cyan-400">↓ {formatBytes(metric.network_rx_bps)}/s</span>
                          <span className="text-slate-500 mx-1">|</span>
                          <span className="text-slate-300">↑ {formatBytes(metric.network_tx_bps)}/s</span>
                        </div>
                      ) : (
                        <span className="text-slate-500">-</span>
                      )}
                    </td>

                    <td className="px-6 py-4 text-slate-400">
                      {metric ? formatDuration(metric.uptime_seconds) : '-'}
                    </td>

                    <td className="px-6 py-4 text-right" onClick={(e) => e.stopPropagation()}>
                      <button
                        onClick={() => setSelectedContainer(container)}
                        className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white border border-slate-700 text-xs transition-colors"
                      >
                        Details
                      </button>
                    </td>
                  </tr>
                );
              })}
              {filteredContainers.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-slate-500 font-mono text-xs">
                    No containers match the query or filter criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Container Details Modal / Slide-over */}
      {selectedContainer && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0f172a] border border-slate-700 rounded-2xl max-w-2xl w-full p-6 space-y-6 shadow-2xl">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div>
                <h3 className="text-lg font-bold text-white flex items-center gap-2">
                  <Server className="w-5 h-5 text-cyan-400" />
                  {selectedContainer.name}
                </h3>
                <p className="text-xs text-slate-400 font-mono mt-0.5">
                  ID: {selectedContainer.id}
                </p>
              </div>
              <button
                onClick={() => setSelectedContainer(null)}
                className="text-slate-400 hover:text-white text-sm p-1 rounded-lg hover:bg-slate-800"
              >
                ✕
              </button>
            </div>

            {/* Container Telemetry Grid */}
            {telemetry[selectedContainer.name] ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 font-mono">
                <div className="p-3 rounded-xl bg-slate-800/50 border border-slate-700/60">
                  <div className="text-[11px] text-slate-400">CPU Usage</div>
                  <div className="text-lg font-bold text-cyan-400 mt-1">
                    {telemetry[selectedContainer.name].cpu_percent.toFixed(2)}%
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-slate-800/50 border border-slate-700/60">
                  <div className="text-[11px] text-slate-400">RAM Usage</div>
                  <div className="text-lg font-bold text-purple-400 mt-1">
                    {telemetry[selectedContainer.name].memory_percent.toFixed(2)}%
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-slate-800/50 border border-slate-700/60">
                  <div className="text-[11px] text-slate-400">Restarts</div>
                  <div className="text-lg font-bold text-amber-400 mt-1">
                    {telemetry[selectedContainer.name].restart_count}
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-slate-800/50 border border-slate-700/60">
                  <div className="text-[11px] text-slate-400">Uptime</div>
                  <div className="text-sm font-bold text-emerald-400 mt-1">
                    {formatDuration(telemetry[selectedContainer.name].uptime_seconds)}
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-slate-800/40 text-slate-400 text-xs font-mono text-center">
                No active live telemetry available for this container.
              </div>
            )}

            {/* Container Meta */}
            <div className="space-y-2 text-xs font-mono">
              <div className="flex justify-between p-2 rounded bg-slate-800/30">
                <span className="text-slate-400">Image:</span>
                <span className="text-slate-200">{selectedContainer.image || 'N/A'}</span>
              </div>
              <div className="flex justify-between p-2 rounded bg-slate-800/30">
                <span className="text-slate-400">Compose Service:</span>
                <span className="text-slate-200">{selectedContainer.compose_service || 'N/A'}</span>
              </div>
              <div className="flex justify-between p-2 rounded bg-slate-800/30">
                <span className="text-slate-400">Compose Project:</span>
                <span className="text-slate-200">{selectedContainer.compose_project || 'N/A'}</span>
              </div>
              <div className="flex justify-between p-2 rounded bg-slate-800/30">
                <span className="text-slate-400">Container State:</span>
                <span className="text-emerald-400 font-bold">{selectedContainer.status}</span>
              </div>
            </div>

            <div className="flex items-center justify-between pt-4 border-t border-slate-800">
              <button
                onClick={() => {
                  navigate(`/monitoring?container=${encodeURIComponent(selectedContainer.name)}`);
                  setSelectedContainer(null);
                }}
                className="px-3.5 py-2 rounded-xl bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40 text-xs font-mono font-medium flex items-center gap-1.5 cursor-pointer transition-colors"
              >
                <Activity className="w-3.5 h-3.5" />
                View Metrics in Monitoring
              </button>
              <button
                onClick={() => setSelectedContainer(null)}
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium cursor-pointer transition-colors"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
