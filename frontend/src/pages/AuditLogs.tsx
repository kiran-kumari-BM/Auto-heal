import React, { useEffect, useState, useMemo } from 'react';
import {
  FileText,
  Search,
  Filter,
  Clock,
  User,
  ChevronLeft,
  ChevronRight,
  Eye,
  Shield,
  Layers,
  Code,
} from 'lucide-react';
import { getAuditEvents } from '../services/api';
import { AuditEvent } from '../types';
import { Badge } from '../components/common/Badge';
import { useConnection } from '../context/ConnectionContext';

export const AuditLogs: React.FC = () => {
  const { refreshKey } = useConnection();
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [limit] = useState<number>(25);
  const [offset, setOffset] = useState<number>(0);

  const [eventTypeFilter, setEventTypeFilter] = useState<string>('all');
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [selectedEvent, setSelectedEvent] = useState<AuditEvent | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    let mounted = true;
    setLoading(true);

    const params: any = { limit, offset };
    if (eventTypeFilter !== 'all') params.event_type = eventTypeFilter;

    getAuditEvents(params)
      .then((res) => {
        if (mounted) {
          setEvents(res.events || []);
          setTotal(res.total || 0);
          setLoading(false);
        }
      })
      .catch((err) => {
        console.error('Failed to load audit events', err);
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [offset, eventTypeFilter, refreshKey]);

  const filteredEvents = useMemo(() => {
    if (!searchTerm) return events;
    return events.filter(
      (e) =>
        e.resource_id.toLowerCase().includes(searchTerm.toLowerCase()) ||
        e.actor.toLowerCase().includes(searchTerm.toLowerCase()) ||
        e.event_type.toLowerCase().includes(searchTerm.toLowerCase()) ||
        JSON.stringify(e.details).toLowerCase().includes(searchTerm.toLowerCase())
    );
  }, [events, searchTerm]);

  const getEventBadgeVariant = (eventType: string) => {
    if (eventType.includes('succeeded') || eventType.includes('resolved')) return 'success';
    if (eventType.includes('failed') || eventType.includes('rejected')) return 'danger';
    if (eventType.includes('requested') || eventType.includes('created')) return 'warning';
    return 'info';
  };

  return (
    <div className="space-y-6">
      {/* Search and Filters */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4 rounded-xl bg-slate-900/60 border border-slate-800/80">
        <div className="relative flex-1 w-full sm:max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search audit trail by actor, resource ID, or payload..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg bg-slate-800/60 border border-slate-700/60 text-slate-200 placeholder-slate-400 text-xs focus:outline-none focus:border-cyan-500/60 font-mono transition-all"
          />
        </div>

        <div className="flex items-center gap-2">
          <select
            value={eventTypeFilter}
            onChange={(e) => {
              setEventTypeFilter(e.target.value);
              setOffset(0);
            }}
            className="bg-slate-800/80 border border-slate-700/80 rounded-lg px-3 py-1.5 text-xs font-mono text-slate-300 focus:outline-none focus:border-cyan-500"
          >
            <option value="all">All Event Types</option>
            <option value="incident_created">incident_created</option>
            <option value="incident_resolved">incident_resolved</option>
            <option value="recovery_approval_requested">recovery_approval_requested</option>
            <option value="recovery_approval_decided">recovery_approval_decided</option>
            <option value="recovery_started">recovery_started</option>
            <option value="recovery_succeeded">recovery_succeeded</option>
            <option value="recovery_failed">recovery_failed</option>
          </select>
        </div>
      </div>

      {/* Events Table */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
        <div className="p-4 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <FileText className="w-4 h-4 text-cyan-400" />
              Immutable Audit Trail
            </h3>
            <p className="text-xs text-slate-400 font-mono">
              Append-only tamper-evident compliance log of operational decisions and state changes
            </p>
          </div>
          <span className="text-xs font-mono text-slate-400">
            Total events: {total}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/40 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
              <tr>
                <th className="px-6 py-3.5">ID</th>
                <th className="px-6 py-3.5">Event Type</th>
                <th className="px-6 py-3.5">Resource</th>
                <th className="px-6 py-3.5">Actor</th>
                <th className="px-6 py-3.5">Timestamp</th>
                <th className="px-6 py-3.5 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredEvents.map((evt) => (
                <tr key={evt.id} className="hover:bg-slate-800/30 transition-colors">
                  <td className="px-6 py-4 font-bold text-slate-300">#{evt.id}</td>

                  <td className="px-6 py-4">
                    <Badge variant={getEventBadgeVariant(evt.event_type)}>
                      {evt.event_type}
                    </Badge>
                  </td>

                  <td className="px-6 py-4">
                    <span className="text-cyan-400">{evt.resource_type}</span>
                    <span className="text-slate-500 mx-1">:</span>
                    <span className="text-slate-200">{evt.resource_id}</span>
                  </td>

                  <td className="px-6 py-4 text-slate-300">
                    <span className="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-slate-300">
                      {evt.actor}
                    </span>
                  </td>

                  <td className="px-6 py-4 text-slate-400 text-[11px]">
                    {new Date(evt.timestamp).toLocaleString()}
                  </td>

                  <td className="px-6 py-4 text-right">
                    <button
                      onClick={() => setSelectedEvent(evt)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white border border-slate-700 text-xs transition-colors cursor-pointer"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      View Payload
                    </button>
                  </td>
                </tr>
              ))}
              {filteredEvents.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center text-slate-500 font-mono text-xs">
                    No audit events match criteria.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <div className="p-4 bg-slate-950/60 border-t border-slate-800 flex items-center justify-between text-xs font-mono text-slate-400">
          <div>
            Showing {Math.min(offset + 1, total)} to {Math.min(offset + limit, total)} of {total} events
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setOffset(Math.max(0, offset - limit))}
              disabled={offset === 0}
              className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white disabled:opacity-40 cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Previous
            </button>
            <button
              onClick={() => setOffset(offset + limit)}
              disabled={offset + limit >= total}
              className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white disabled:opacity-40 cursor-pointer"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* JSON Payload Inspector Modal */}
      {selectedEvent && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0f172a] border border-slate-700 rounded-2xl max-w-xl w-full p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div>
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <Code className="w-5 h-5 text-cyan-400" />
                  Audit Event #{selectedEvent.id}: {selectedEvent.event_type}
                </h3>
                <p className="text-xs text-slate-400 font-mono mt-0.5">
                  Actor: {selectedEvent.actor} • Time: {new Date(selectedEvent.timestamp).toISOString()}
                </p>
              </div>
              <button
                onClick={() => setSelectedEvent(null)}
                className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800"
              >
                ✕
              </button>
            </div>

            <div className="space-y-2">
              <div className="text-xs font-mono text-slate-400">Structured Payload:</div>
              <pre className="p-4 rounded-xl bg-black/80 border border-slate-800 text-cyan-300 font-mono text-xs overflow-x-auto max-h-72">
                {JSON.stringify(
                  typeof selectedEvent.details === 'string'
                    ? JSON.parse(selectedEvent.details)
                    : selectedEvent.details,
                  null,
                  2
                )}
              </pre>
            </div>

            <div className="flex justify-end pt-2">
              <button
                onClick={() => setSelectedEvent(null)}
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium cursor-pointer"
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
