import React, { useEffect, useState, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Activity,
  Cpu,
  HardDrive,
  Network,
  Clock,
  Filter,
  RefreshCw,
  Sliders,
  ChevronDown,
  AlertTriangle,
  Radio,
} from 'lucide-react';
import {
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Legend,
} from 'recharts';
import { getContainers, getTelemetryHistory, getTelemetrySnapshot } from '../services/api';
import { Container, TelemetryMetric } from '../types';
import { useConnection } from '../context/ConnectionContext';

export const Monitoring: React.FC = () => {
  const { refreshKey } = useConnection();
  const [searchParams, setSearchParams] = useSearchParams();
  const containerParam = searchParams.get('container') || '';

  const [containers, setContainers] = useState<Container[]>([]);
  const [selectedContainer, setSelectedContainer] = useState<string>('');
  const [timeWindowMinutes, setTimeWindowMinutes] = useState<number>(30);
  const [refreshIntervalSec, setRefreshIntervalSec] = useState<number>(10);
  const [metrics, setMetrics] = useState<TelemetryMetric[]>([]);
  const [latestSnapshot, setLatestSnapshot] = useState<TelemetryMetric | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  // Load container list and prioritize running containers
  useEffect(() => {
    let mounted = true;
    getContainers().then((res) => {
      if (mounted) {
        const contList = res.containers || [];
        // Sort containers: running first, then alphabetical
        const sorted = [...contList].sort((a, b) => {
          if (a.running === b.running) {
            return a.name.localeCompare(b.name);
          }
          return a.running ? -1 : 1;
        });
        setContainers(sorted);

        if (sorted.length > 0) {
          // 1. If URL container parameter matches
          const matchFromUrl = sorted.find(
            (c) => c.name === containerParam || c.id === containerParam
          );
          if (matchFromUrl) {
            setSelectedContainer(matchFromUrl.name);
          } else if (!selectedContainer) {
            // 2. Prioritize 'autoheal-target' if running
            const targetRunning = sorted.find((c) => c.name === 'autoheal-target' && c.running);
            if (targetRunning) {
              setSelectedContainer(targetRunning.name);
              setSearchParams({ container: targetRunning.name }, { replace: true });
            } else {
              // 3. Fallback to first running container
              const firstRunning = sorted.find((c) => c.running);
              if (firstRunning) {
                setSelectedContainer(firstRunning.name);
                setSearchParams({ container: firstRunning.name }, { replace: true });
              } else {
                setSelectedContainer(sorted[0].name);
              }
            }
          }
        }
      }
    });
    return () => {
      mounted = false;
    };
  }, [containerParam]);

  const handleContainerChange = (name: string) => {
    setSelectedContainer(name);
    setSearchParams({ container: name });
  };

  const currentContainerObj = useMemo(() => {
    return containers.find((c) => c.name === selectedContainer);
  }, [containers, selectedContainer]);

  const activeRunningContainer = useMemo(() => {
    return (
      containers.find((c) => c.name === 'autoheal-target' && c.running) ||
      containers.find((c) => c.running)
    );
  }, [containers]);

  // Fetch telemetry history for selected container
  useEffect(() => {
    let mounted = true;
    if (!selectedContainer) return;

    const fetchHistory = async () => {
      try {
        const res = await getTelemetryHistory({
          container_name: selectedContainer,
          minutes: timeWindowMinutes,
          limit: 150,
        });

        if (mounted) {
          const sorted = (res.history || []).sort(
            (a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()
          );
          setMetrics(sorted);
          if (sorted.length > 0) {
            setLatestSnapshot(sorted[sorted.length - 1]);
          }
          setLoading(false);
        }
      } catch (err) {
        console.error('Failed to load telemetry history', err);
        if (mounted) setLoading(false);
      }
    };

    fetchHistory();

    if (refreshIntervalSec > 0) {
      const timer = setInterval(fetchHistory, refreshIntervalSec * 1000);
      return () => clearInterval(timer);
    }
  }, [selectedContainer, timeWindowMinutes, refreshIntervalSec, refreshKey]);

  // Format data points for charts
  const chartData = useMemo(() => {
    return metrics.map((m) => ({
      time: new Date(m.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      cpu: Number(m.cpu_percent.toFixed(2)),
      memory: Number(m.memory_percent.toFixed(2)),
      netRxKbps: Number((m.network_rx_bps / 1024).toFixed(2)),
      netTxKbps: Number((m.network_tx_bps / 1024).toFixed(2)),
      diskReadKbps: Number((m.disk_read_bps / 1024).toFixed(2)),
      diskWriteKbps: Number((m.disk_write_bps / 1024).toFixed(2)),
    }));
  }, [metrics]);

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  return (
    <div className="space-y-6">
      {/* Controls Bar */}
      <div className="p-4 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
        {/* Container Selector */}
        <div className="flex items-center gap-3">
          <label className="text-xs text-slate-400 font-mono flex items-center gap-1.5">
            <Sliders className="w-3.5 h-3.5 text-cyan-400" /> Target Container:
          </label>
          <div className="relative">
            <select
              value={selectedContainer}
              onChange={(e) => handleContainerChange(e.target.value)}
              className="appearance-none bg-slate-800/80 border border-slate-700/80 rounded-xl px-4 py-2 pr-8 text-xs font-mono text-cyan-300 focus:outline-none focus:border-cyan-500 cursor-pointer"
            >
              {containers.length > 0 ? (
                <>
                  {containers.filter((c) => c.running).length > 0 && (
                    <optgroup label="Running Containers">
                      {containers
                        .filter((c) => c.running)
                        .map((c) => (
                          <option key={c.id} value={c.name}>
                            ● {c.name} (running)
                          </option>
                        ))}
                    </optgroup>
                  )}
                  {containers.filter((c) => !c.running).length > 0 && (
                    <optgroup label="Stopped / Offline Containers">
                      {containers
                        .filter((c) => !c.running)
                        .map((c) => (
                          <option key={c.id} value={c.name}>
                            ○ {c.name} (offline)
                          </option>
                        ))}
                    </optgroup>
                  )}
                </>
              ) : (
                <option value="">No containers discovered</option>
              )}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>

        {/* Time Window & Refresh Interval */}
        <div className="flex items-center gap-4">
          {/* Time Window */}
          <div className="flex items-center gap-1.5 bg-slate-800/40 p-1 rounded-xl border border-slate-800">
            {[15, 30, 60, 120].map((mins) => (
              <button
                key={mins}
                onClick={() => setTimeWindowMinutes(mins)}
                className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-all cursor-pointer ${
                  timeWindowMinutes === mins
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {mins}m
              </button>
            ))}
          </div>

          {/* Auto Refresh */}
          <div className="flex items-center gap-2">
            <label className="text-xs text-slate-400 font-mono hidden sm:inline">Refresh:</label>
            <select
              value={refreshIntervalSec}
              onChange={(e) => setRefreshIntervalSec(Number(e.target.value))}
              className="bg-slate-800/80 border border-slate-700/80 rounded-lg px-2.5 py-1.5 text-xs font-mono text-slate-300 focus:outline-none focus:border-cyan-500"
            >
              <option value={5}>5s</option>
              <option value={10}>10s</option>
              <option value={30}>30s</option>
              <option value={0}>Paused</option>
            </select>
          </div>
        </div>
      </div>

      {/* Offline Container Notice & One-Click Switch */}
      {currentContainerObj && !currentContainerObj.running && (
        <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex flex-wrap items-center justify-between gap-3 text-xs font-mono text-amber-300">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
            <span>
              Target container <strong className="text-white font-bold">{selectedContainer}</strong> is currently offline. Telemetry is gathered for active running containers.
            </span>
          </div>
          {activeRunningContainer && (
            <button
              onClick={() => handleContainerChange(activeRunningContainer.name)}
              className="px-3 py-1.5 bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 border border-amber-500/40 rounded-xl transition-all cursor-pointer font-semibold flex items-center gap-1.5 shadow-sm"
            >
              <span>Switch to</span>
              <span className="text-white font-bold">{activeRunningContainer.name}</span>
              <span className="text-[10px] bg-emerald-500/20 text-emerald-400 px-1.5 py-0.5 rounded border border-emerald-500/30">running</span>
            </button>
          )}
        </div>
      )}

      {/* Real-time Telemetry Stats Pill Bar */}
      {latestSnapshot && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
            <div>
              <div className="text-[11px] text-slate-400 font-mono">Current CPU %</div>
              <div
                className={`text-xl font-bold font-mono mt-1 ${
                  latestSnapshot.cpu_percent >= 80 ? 'text-rose-400' : 'text-cyan-400'
                }`}
              >
                {latestSnapshot.cpu_percent.toFixed(2)}%
              </div>
            </div>
            <Cpu className="w-5 h-5 text-slate-500" />
          </div>

          <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
            <div>
              <div className="text-[11px] text-slate-400 font-mono">Memory % / Usage</div>
              <div className="text-xl font-bold font-mono text-purple-400 mt-1">
                {latestSnapshot.memory_percent.toFixed(2)}%
              </div>
              <div className="text-[10px] text-slate-400 font-mono">
                {formatBytes(latestSnapshot.memory_usage_bytes)} / {formatBytes(latestSnapshot.memory_limit_bytes)}
              </div>
            </div>
            <HardDrive className="w-5 h-5 text-slate-500" />
          </div>

          <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
            <div>
              <div className="text-[11px] text-slate-400 font-mono">Net I/O Throughput</div>
              <div className="text-sm font-bold font-mono text-emerald-400 mt-1">
                ↓ {formatBytes(latestSnapshot.network_rx_bps)}/s
              </div>
              <div className="text-[11px] font-mono text-slate-300">
                ↑ {formatBytes(latestSnapshot.network_tx_bps)}/s
              </div>
            </div>
            <Network className="w-5 h-5 text-slate-500" />
          </div>

          <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
            <div>
              <div className="text-[11px] text-slate-400 font-mono">Disk I/O Throughput</div>
              <div className="text-sm font-bold font-mono text-cyan-400 mt-1">
                R: {formatBytes(latestSnapshot.disk_read_bps)}/s
              </div>
              <div className="text-[11px] font-mono text-slate-300">
                W: {formatBytes(latestSnapshot.disk_write_bps)}/s
              </div>
            </div>
            <Activity className="w-5 h-5 text-slate-500" />
          </div>
        </div>
      )}

      {/* Grid of 2 Large High-Resolution Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* CPU Utilization Chart */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Cpu className="w-4 h-4 text-cyan-400" />
                CPU Utilization %
              </h3>
              <p className="text-xs text-slate-400 font-mono">
                Thresholds: Warning (80%) • Critical (95%)
              </p>
            </div>
            <span className="text-xs font-mono text-cyan-400 bg-cyan-500/10 px-2 py-0.5 rounded border border-cyan-500/20">
              {metrics.length} samples
            </span>
          </div>

          <div className="h-64 w-full">
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="cpuArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#06b6d4" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis stroke="#64748b" domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '0.75rem',
                      color: '#f8fafc',
                      fontSize: '12px',
                    }}
                  />
                  <ReferenceLine y={80} stroke="#f59e0b" strokeDasharray="3 3" label={{ value: 'Warn 80%', fill: '#f59e0b', fontSize: 10 }} />
                  <ReferenceLine y={95} stroke="#f43f5e" strokeDasharray="3 3" label={{ value: 'Crit 95%', fill: '#f43f5e', fontSize: 10 }} />
                  <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#06b6d4" strokeWidth={2} fillOpacity={1} fill="url(#cpuArea)" />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-slate-500 text-xs font-mono">
                No telemetry recorded in this time window
              </div>
            )}
          </div>
        </div>

        {/* Memory Utilization Chart */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <HardDrive className="w-4 h-4 text-purple-400" />
                Memory Utilization %
              </h3>
              <p className="text-xs text-slate-400 font-mono">
                Thresholds: Warning (80%) • Critical (95%)
              </p>
            </div>
            <span className="text-xs font-mono text-purple-400 bg-purple-500/10 px-2 py-0.5 rounded border border-purple-500/20">
              {metrics.length} samples
            </span>
          </div>

          <div className="h-64 w-full">
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="memArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#a855f7" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#a855f7" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis stroke="#64748b" domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '0.75rem',
                      color: '#f8fafc',
                      fontSize: '12px',
                    }}
                  />
                  <ReferenceLine y={80} stroke="#f59e0b" strokeDasharray="3 3" label={{ value: 'Warn 80%', fill: '#f59e0b', fontSize: 10 }} />
                  <ReferenceLine y={95} stroke="#f43f5e" strokeDasharray="3 3" label={{ value: 'Crit 95%', fill: '#f43f5e', fontSize: 10 }} />
                  <Area type="monotone" dataKey="memory" name="RAM %" stroke="#a855f7" strokeWidth={2} fillOpacity={1} fill="url(#memArea)" />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-slate-500 text-xs font-mono">
                No telemetry recorded in this time window
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Network & Disk I/O Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Network Throughput */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Network className="w-4 h-4 text-emerald-400" />
                Network Traffic (KB/s)
              </h3>
              <p className="text-xs text-slate-400 font-mono">
                Real-time calculated ingress (RX) and egress (TX) throughput
              </p>
            </div>
          </div>

          <div className="h-56 w-full">
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '0.75rem',
                      color: '#f8fafc',
                      fontSize: '12px',
                    }}
                  />
                  <Legend />
                  <Line type="monotone" dataKey="netRxKbps" name="RX KB/s" stroke="#10b981" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="netTxKbps" name="TX KB/s" stroke="#38bdf8" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-slate-500 text-xs font-mono">
                No network throughput data available
              </div>
            )}
          </div>
        </div>

        {/* Disk Throughput */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Activity className="w-4 h-4 text-amber-400" />
                Disk I/O Throughput (KB/s)
              </h3>
              <p className="text-xs text-slate-400 font-mono">
                Real-time calculated block device read and write throughput
              </p>
            </div>
          </div>

          <div className="h-56 w-full">
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '0.75rem',
                      color: '#f8fafc',
                      fontSize: '12px',
                    }}
                  />
                  <Legend />
                  <Line type="monotone" dataKey="diskReadKbps" name="Read KB/s" stroke="#f59e0b" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="diskWriteKbps" name="Write KB/s" stroke="#ec4899" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-slate-500 text-xs font-mono">
                No disk throughput data available
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
