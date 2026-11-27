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
  Lock,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Share2,
  AlertTriangle,
  Zap,
} from 'lucide-react';
import {
  getContainers,
  getTelemetrySnapshot,
  getTopology,
  getBlastRadius,
} from '../services/api';
import {
  Container,
  TelemetryMetric,
  TopologyResponse,
  BlastRadiusResponse,
  TopologyNode,
} from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';
import { useToast } from '../context/ToastContext';

export const Infrastructure: React.FC = () => {
  const navigate = useNavigate();
  const { refreshKey } = useConnection();
  const { addToast } = useToast();
  const [activeTab, setActiveTab] = useState<'fleet' | 'topology'>('fleet');
  const [containers, setContainers] = useState<Container[]>([]);
  const [telemetry, setTelemetry] = useState<Record<string, TelemetryMetric>>({});
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'running' | 'stopped'>('all');
  const [selectedContainer, setSelectedContainer] = useState<Container | null>(null);
  const [loading, setLoading] = useState(true);

  // Topology & Blast Radius State
  const [topology, setTopology] = useState<TopologyResponse | null>(null);
  const [topologyLoading, setTopologyLoading] = useState(false);
  const [selectedBlastTarget, setSelectedBlastTarget] = useState<string>('autoheal-target');
  const [blastRadius, setBlastRadius] = useState<BlastRadiusResponse | null>(null);
  const [blastLoading, setBlastLoading] = useState<boolean>(false);

  const projectGroups = useMemo(() => {
    if (!topology?.nodes) return {};
    const map: Record<string, TopologyNode[]> = {};
    for (const node of topology.nodes) {
      const proj = node.compose_project || 'unassigned';
      if (!map[proj]) map[proj] = [];
      map[proj].push(node);
    }
    return map;
  }, [topology]);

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

  useEffect(() => {
    let mounted = true;
    if (activeTab === 'topology') {
      setTopologyLoading(true);
      getTopology()
        .then((res) => {
          if (mounted) {
            setTopology(res);
            setTopologyLoading(false);
            if (!selectedBlastTarget && res.nodes.length > 0) {
              setSelectedBlastTarget(res.nodes[0].name);
            }
          }
        })
        .catch((err) => {
          console.error('Failed to load topology', err);
          if (mounted) setTopologyLoading(false);
        });
    }
    return () => {
      mounted = false;
    };
  }, [activeTab, refreshKey]);

  useEffect(() => {
    let mounted = true;
    if (activeTab === 'topology' && selectedBlastTarget) {
      setBlastLoading(true);
      getBlastRadius(selectedBlastTarget)
        .then((res) => {
          if (mounted) {
            setBlastRadius(res);
            setBlastLoading(false);
          }
        })
        .catch((err) => {
          console.error('Failed to load blast radius', err);
          if (mounted) setBlastLoading(false);
        });
    }
    return () => {
      mounted = false;
    };
  }, [activeTab, selectedBlastTarget, refreshKey]);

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
      {/* Top Tab Navigation */}
      <div className="flex items-center gap-3 border-b border-slate-800 pb-3">
        <button
          onClick={() => setActiveTab('fleet')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono transition-all cursor-pointer ${
            activeTab === 'fleet'
              ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Server className="w-3.5 h-3.5" />
          Fleet List ({containers.length})
        </button>

        <button
          onClick={() => setActiveTab('topology')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono transition-all cursor-pointer ${
            activeTab === 'topology'
              ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Share2 className="w-3.5 h-3.5" />
          Dependency Topology & Blast Radius
        </button>
      </div>

      {activeTab === 'fleet' ? (
        <>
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
        </>
      ) : (
        /* Topology & Blast Radius View */
        <div className="space-y-6">
          {/* Safeguard & Disclaimer Banner */}
          <div className="p-5 rounded-2xl bg-gradient-to-r from-cyan-950/40 via-slate-900/60 to-slate-900/60 border border-cyan-500/30 flex items-start gap-4">
            <div className="p-2.5 rounded-xl bg-cyan-500/20 text-cyan-400 shrink-0 mt-0.5">
              <Lock className="w-5 h-5 text-emerald-400" />
            </div>
            <div className="text-xs space-y-1">
              <div className="font-semibold text-white text-sm flex items-center gap-2">
                Dependency-Aware Topology & Core Data Protection
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 uppercase">
                  Protected Core Architecture
                </span>
              </div>
              <p className="text-slate-300 leading-relaxed font-sans">
                <strong>Protected Data Stores:</strong> <code>ridenow-postgres</code> and <code>ridenow-redis</code> are identified as critical databases and isolated in Compose project <code>infrastructure</code>. They are strictly non-recoverable via auto-remediation and will never experience restart downtime during app recoveries.
              </p>
              <p className="text-slate-400 text-[11px] font-mono pt-1">
                Notice: Relationships distinguish <strong>Confirmed Compose Dependencies</strong> (declared via <code>com.docker.compose.depends_on</code>) from <strong>Shared Docker Networks</strong> (where application-level dependency is explicitly marked unverified).
              </p>
            </div>
          </div>

          {topologyLoading ? (
            <div className="p-16 flex flex-col items-center justify-center text-slate-400 font-mono text-xs gap-3">
              <Activity className="w-8 h-8 animate-spin text-cyan-400" />
              <span>Scanning Docker labels, networks, and compose topologies...</span>
            </div>
          ) : (
            <>
              {/* Blast Radius Interactive Inspector */}
              <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-800">
                  <div className="flex items-center gap-2">
                    <Zap className="w-4 h-4 text-amber-400" />
                    <h3 className="text-sm font-semibold text-white">Interactive Blast Radius Inspector</h3>
                  </div>

                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono text-slate-400">Target Container:</span>
                    <select
                      value={selectedBlastTarget}
                      onChange={(e) => setSelectedBlastTarget(e.target.value)}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none focus:border-cyan-500"
                    >
                      {topology?.nodes.map((node) => (
                        <option key={node.name} value={node.name}>
                          {node.name} {node.is_critical ? '(Critical DB)' : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {blastLoading ? (
                  <div className="py-8 text-center text-slate-400 font-mono text-xs">
                    Calculating blast radius for {selectedBlastTarget}...
                  </div>
                ) : blastRadius ? (
                  <div className="space-y-4 font-mono text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-slate-950/60 border border-slate-800">
                      <div className="flex items-center gap-3">
                        <span className="text-slate-300 font-bold font-sans text-sm">{blastRadius.container_name}</span>
                        <Badge
                          variant={
                            blastRadius.risk_level === 'LOW'
                              ? 'success'
                              : blastRadius.risk_level === 'MEDIUM'
                              ? 'warning'
                              : 'danger'
                          }
                        >
                          RISK LEVEL: {blastRadius.risk_level}
                        </Badge>
                        {blastRadius.is_critical && (
                          <span className="px-2 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30 text-[10px] font-bold">
                            PROTECTED DATABASE
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-4 text-[11px]">
                        <div>
                          <span className="text-slate-400">Can Restart Safely: </span>
                          <strong className={!blastRadius.is_critical ? 'text-emerald-400' : 'text-rose-400'}>
                            {!blastRadius.is_critical ? 'YES' : 'NO (PROTECTED)'}
                          </strong>
                        </div>
                        <div>
                          <span className="text-slate-400">Downtime Estimate: </span>
                          <strong className="text-amber-300">
                            {blastRadius.is_critical ? '0s (Protected)' : '3-8s (Fast Restart)'}
                          </strong>
                        </div>
                      </div>
                    </div>

                    <p className="text-slate-300 text-xs font-sans leading-relaxed">
                      {blastRadius.summary}
                    </p>

                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      {/* Direct Dependents */}
                      <div className="p-3.5 rounded-xl bg-slate-950/40 border border-slate-800 space-y-1.5">
                        <div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                          Direct Dependents ({blastRadius.direct_dependents.length})
                        </div>
                        {blastRadius.direct_dependents.length > 0 ? (
                          blastRadius.direct_dependents.map((d, i) => (
                            <div key={i} className="text-amber-300 text-xs">
                              • <strong>{d.name}</strong> <span className="text-[10px] text-slate-400">({d.impact})</span>
                            </div>
                          ))
                        ) : (
                          <div className="text-slate-500 text-[11px]">No services depend on this container.</div>
                        )}
                      </div>

                      {/* Same Project Peers */}
                      <div className="p-3.5 rounded-xl bg-slate-950/40 border border-slate-800 space-y-1.5">
                        <div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                          Same Project Peers ({blastRadius.project_peers.length})
                        </div>
                        {blastRadius.project_peers.length > 0 ? (
                          blastRadius.project_peers.map((p, i) => (
                            <div key={i} className="text-cyan-300 text-xs">
                              • <strong>{p.name}</strong>
                            </div>
                          ))
                        ) : (
                          <div className="text-slate-500 text-[11px]">Standalone service.</div>
                        )}
                      </div>

                      {/* Shared Network Peers */}
                      <div className="p-3.5 rounded-xl bg-slate-950/40 border border-slate-800 space-y-1.5">
                        <div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                          Shared Network Peers ({blastRadius.shared_network_peers.length})
                        </div>
                        {blastRadius.shared_network_peers.length > 0 ? (
                          blastRadius.shared_network_peers.slice(0, 4).map((p, i) => (
                            <div key={i} className="text-slate-300 text-[11px] truncate">
                              • {p.name} <span className="text-[10px] text-slate-500">({p.shared_networks ? p.shared_networks.join(', ') : 'network'})</span>
                            </div>
                          ))
                        ) : (
                          <div className="text-slate-500 text-[11px]">Isolated network.</div>
                        )}
                        {blastRadius.shared_network_peers.length > 4 && (
                          <div className="text-[10px] text-slate-500">
                            + {blastRadius.shared_network_peers.length - 4} more
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                ) : null}
              </div>

              {/* Compose Projects Grouping */}
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                      <Layers className="w-4 h-4 text-cyan-400" />
                      Docker Compose Projects & Service Isolation
                    </h3>
                    <p className="text-xs text-slate-400 font-mono">
                      Containers segmented by <code>com.docker.compose.project</code>
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {Object.entries(projectGroups).map(([project, nodes]) => (
                    <div
                      key={project}
                      className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-3"
                    >
                      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                        <span className="font-bold text-white text-xs font-mono">
                          Project: <span className="text-cyan-400">{project}</span>
                        </span>
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                          {nodes.length} services
                        </span>
                      </div>

                      <div className="space-y-2">
                        {nodes.map((node) => (
                          <div
                            key={node.name}
                            onClick={() => setSelectedBlastTarget(node.name)}
                            className={`p-2.5 rounded-lg border text-xs font-mono flex items-center justify-between cursor-pointer transition-colors ${
                              selectedBlastTarget === node.name
                                ? 'bg-cyan-950/40 border-cyan-500/50 text-cyan-200'
                                : 'bg-slate-950/40 border-slate-800 hover:border-slate-700 text-slate-300'
                            }`}
                          >
                            <div className="flex items-center gap-2">
                              {node.is_critical ? (
                                <Lock className="w-3.5 h-3.5 text-emerald-400" />
                              ) : (
                                <Server className="w-3.5 h-3.5 text-cyan-400" />
                              )}
                              <span className="font-semibold">{node.name}</span>
                              {node.compose_service && (
                                <span className="text-[10px] text-slate-500">
                                  ({node.compose_service})
                                </span>
                              )}
                            </div>

                            <div className="flex items-center gap-2">
                              {node.is_critical && (
                                <span className="text-[10px] px-1.5 py-0.2 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                                  PROTECTED
                                </span>
                              )}
                              <span
                                className={`text-[10px] px-1.5 py-0.2 rounded ${
                                  node.status === 'running'
                                    ? 'bg-emerald-500/10 text-emerald-400'
                                    : 'bg-slate-800 text-slate-400'
                                }`}
                              >
                                {node.status}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Verified Relationships Table */}
              <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
                <div className="p-4 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-white">Discovered Dependency Relationships</h3>
                    <p className="text-xs text-slate-400 font-mono">
                      Categorized by verified Compose labels vs shared network connectivity
                    </p>
                  </div>
                  <Badge variant="neutral">{topology?.relationships.length || 0} RELATIONSHIPS</Badge>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="bg-slate-950/40 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
                      <tr>
                        <th className="px-6 py-3.5">Source Container</th>
                        <th className="px-6 py-3.5">Target Dependency</th>
                        <th className="px-6 py-3.5">Relationship Type</th>
                        <th className="px-6 py-3.5">Verification Status</th>
                        <th className="px-6 py-3.5">Details</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {topology?.relationships.map((rel, idx) => (
                        <tr key={idx} className="hover:bg-slate-800/30 transition-colors">
                          <td className="px-6 py-4 font-bold text-white">{rel.source}</td>
                          <td className="px-6 py-4 text-cyan-300 font-semibold">{rel.target}</td>
                          <td className="px-6 py-4">
                            <span
                              className={`px-2 py-0.5 rounded text-[11px] ${
                                rel.confidence === 'confirmed'
                                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                                  : 'bg-slate-800 text-slate-400 border border-slate-700'
                              }`}
                            >
                              {rel.label || (rel.type === 'explicit_dependency'
                                ? 'Compose depends_on'
                                : 'Shared Network')}
                            </span>
                          </td>
                          <td className="px-6 py-4">
                            {rel.confidence === 'confirmed' ? (
                              <span className="text-emerald-400 flex items-center gap-1 font-semibold">
                                <CheckCircle className="w-3.5 h-3.5" />
                                Confirmed in Compose
                              </span>
                            ) : (
                              <span className="text-slate-400 flex items-center gap-1">
                                <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                                Network Only (Unverified App Link)
                              </span>
                            )}
                          </td>
                          <td className="px-6 py-4 text-slate-400 text-[11px] max-w-sm truncate">
                            {rel.description}
                          </td>
                        </tr>
                      ))}
                      {(!topology?.relationships || topology.relationships.length === 0) && (
                        <tr>
                          <td colSpan={5} className="px-6 py-8 text-center text-slate-500">
                            No container relationships discovered.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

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
