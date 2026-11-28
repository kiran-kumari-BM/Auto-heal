import React, { useEffect, useState } from 'react';
import {
  Box,
  Plus,
  Key,
  Copy,
  RefreshCw,
  ShieldAlert,
  CheckCircle2,
  Clock,
  Terminal,
  Activity,
  FileCode2,
  Trash2,
  Zap,
  AlertTriangle,
} from 'lucide-react';
import {
  listApplications,
  enrollApplication,
  rotateApplicationToken,
  revokeApplicationTokens,
  getApplicationTelemetry,
  testOtlpConnection,
} from '../services/api';
import { Badge } from '../components/common/Badge';
import { useToast } from '../context/ToastContext';

const TECHNOLOGIES = [
  { id: 'Python / Flask', label: 'Python / Flask', badge: 'PY' },
  { id: 'Node.js', label: 'Node.js', badge: 'JS' },
  { id: 'Java', label: 'Java', badge: 'JVM' },
  { id: 'Go', label: 'Go', badge: 'GO' },
  { id: '.NET', label: '.NET', badge: 'NET' },
];

const ENVIRONMENTS = ['Development', 'Testing', 'Production'];

export const Applications: React.FC = () => {
  const { addToast } = useToast();

  const [apps, setApps] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [showWizard, setShowWizard] = useState(false);

  // Enrollment Wizard State
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3>(1);
  const [technology, setTechnology] = useState('Python / Flask');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [environment, setEnvironment] = useState('Development');
  const [metricsEnabled, setMetricsEnabled] = useState(true);
  const [logsEnabled, setLogsEnabled] = useState(true);
  const [tracesEnabled, setTracesEnabled] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  // Newly Enrolled Credential Result (Shown Once!)
  const [enrolledResult, setEnrolledResult] = useState<any | null>(null);
  const [testingConn, setTestingConn] = useState(false);

  // Telemetry Inspector Modal
  const [inspectApp, setInspectApp] = useState<any | null>(null);
  const [inspectData, setInspectData] = useState<any | null>(null);

  const loadApps = async () => {
    try {
      const res = await listApplications();
      setApps(res.applications || []);
    } catch (err: any) {
      console.error('Failed to load applications', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadApps();
  }, []);

  const copyText = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    addToast('info', 'Copied', `${label} copied to clipboard`);
  };

  const handleEnroll = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    try {
      const res = await enrollApplication({
        name: name.trim(),
        description: description.trim(),
        technology,
        environment,
        metrics_enabled: metricsEnabled,
        logs_enabled: logsEnabled,
        traces_enabled: tracesEnabled,
      });
      setEnrolledResult(res);
      setWizardStep(3);
      addToast('success', 'Application Enrolled', `Generated App ID: ${res.application.app_uid}`);
      loadApps();
    } catch (err: any) {
      addToast('error', 'Enrollment Failed', err.response?.data?.detail || err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleTestConnection = async () => {
    if (!enrolledResult?.ingestion_token) return;
    setTestingConn(true);
    try {
      const res = await testOtlpConnection(enrolledResult.ingestion_token);
      addToast('success', 'OTLP Signal Verified', `App ${res.application_id} connected & ingested metrics!`);
      loadApps();
    } catch (err: any) {
      addToast('error', 'Connection Test Failed', err.response?.data?.detail || err.message);
    } finally {
      setTestingConn(false);
    }
  };

  const handleRotateToken = async (appUid: string) => {
    try {
      const res = await rotateApplicationToken(appUid);
      addToast('warning', 'Token Rotated (Shown Once)', `New token: ${res.ingestion_token}`);
      navigator.clipboard.writeText(res.ingestion_token);
      loadApps();
    } catch (err: any) {
      addToast('error', 'Rotate Failed', err.response?.data?.detail || err.message);
    }
  };

  const handleRevoke = async (appUid: string) => {
    try {
      await revokeApplicationTokens(appUid);
      addToast('info', 'Credential Revoked', `All active ingestion tokens revoked for ${appUid}`);
      loadApps();
    } catch (err: any) {
      addToast('error', 'Revoke Failed', err.response?.data?.detail || err.message);
    }
  };

  const handleInspectTelemetry = async (appRec: any) => {
    setInspectApp(appRec);
    setInspectData(null);
    try {
      const data = await getApplicationTelemetry(appRec.app_uid);
      setInspectData(data);
    } catch (err: any) {
      addToast('error', 'Load Telemetry Failed', err.message);
    }
  };

  const resetWizard = () => {
    setShowWizard(false);
    setWizardStep(1);
    setName('');
    setDescription('');
    setEnrolledResult(null);
  };

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="p-5 rounded-2xl bg-gradient-to-r from-cyan-950/40 via-slate-900/60 to-slate-900/60 border border-cyan-500/30 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-4">
          <div className="p-2.5 rounded-xl bg-cyan-500/20 text-cyan-400 shrink-0 mt-0.5">
            <Box className="w-5 h-5" />
          </div>
          <div className="text-xs space-y-1">
            <div className="font-semibold text-white text-sm">
              Multi-Tenant Application Registry &amp; OTLP Ingestion
            </div>
            <p className="text-slate-300 leading-relaxed font-sans">
              Enroll applications under your organization to generate scoped <strong>Application IDs</strong> and <strong>Ingestion Tokens</strong>. Data is authenticated at the OTLP gateway and strictly isolated per tenant.
            </p>
          </div>
        </div>
        <button
          onClick={() => {
            resetWizard();
            setShowWizard(true);
          }}
          className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-xs flex items-center gap-2 shadow-lg shadow-cyan-500/20 cursor-pointer shrink-0"
        >
          <Plus className="w-4 h-4" />
          Register Application
        </button>
      </div>

      {/* SigNoz-Style Enrollment Wizard */}
      {showWizard && (
        <div className="p-6 rounded-2xl bg-[#0b1120] border border-cyan-500/30 shadow-2xl space-y-6">
          <div className="flex items-center justify-between border-b border-slate-800 pb-4">
            <div>
              <h3 className="text-base font-bold text-white">Application Monitoring Onboarding</h3>
              <p className="text-xs text-slate-400 font-mono">
                Step {wizardStep} of 3 •{' '}
                {wizardStep === 1
                  ? 'Select Data Source & Service Name'
                  : wizardStep === 2
                  ? 'Environment & Telemetry Signals'
                  : 'Credentials & OpenTelemetry Collector Setup'}
              </p>
            </div>
            <button onClick={resetWizard} className="text-slate-400 hover:text-white text-sm cursor-pointer">
              ✕
            </button>
          </div>

          {wizardStep === 1 && (
            <div className="space-y-5">
              <div>
                <label className="block text-xs font-mono text-slate-400 mb-2">
                  * Select Data Source / Technology
                </label>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                  {TECHNOLOGIES.map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setTechnology(t.id)}
                      className={`p-4 rounded-xl border text-center space-y-2 transition-all cursor-pointer ${
                        technology === t.id
                          ? 'bg-cyan-500/15 border-cyan-400 text-white shadow-md shadow-cyan-500/10'
                          : 'bg-slate-900/60 border-slate-800 text-slate-400 hover:border-slate-700'
                      }`}
                    >
                      <div className="text-xs font-mono font-bold text-cyan-400">{t.badge}</div>
                      <div className="text-xs font-semibold">{t.label}</div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 font-mono text-xs">
                <div>
                  <label className="block text-slate-400 mb-1.5">* Application / Service Name</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Image Processing Workload"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1.5">Description</label>
                  <input
                    type="text"
                    placeholder="e.g. Flask worker processing image uploads"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-700 text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={!name.trim()}
                  onClick={() => setWizardStep(2)}
                  className="px-5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs cursor-pointer disabled:opacity-50"
                >
                  Next: Environment &amp; Signals →
                </button>
              </div>
            </div>
          )}

          {wizardStep === 2 && (
            <form onSubmit={handleEnroll} className="space-y-5 font-mono text-xs">
              <div>
                <label className="block text-slate-400 mb-2">Environment</label>
                <div className="flex gap-3">
                  {ENVIRONMENTS.map((env) => (
                    <button
                      key={env}
                      type="button"
                      onClick={() => setEnvironment(env)}
                      className={`px-4 py-2 rounded-xl border cursor-pointer ${
                        environment === env
                          ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                          : 'bg-slate-900 border-slate-800 text-slate-400'
                      }`}
                    >
                      {env}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-2">Telemetry Signals to Ingest</label>
                <div className="grid grid-cols-3 gap-3">
                  <label className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={metricsEnabled}
                      onChange={(e) => setMetricsEnabled(e.target.checked)}
                    />
                    <span className="text-slate-200">Metrics (OTLP)</span>
                  </label>
                  <label className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={logsEnabled}
                      onChange={(e) => setLogsEnabled(e.target.checked)}
                    />
                    <span className="text-slate-200">Logs (OTLP)</span>
                  </label>
                  <label className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={tracesEnabled}
                      onChange={(e) => setTracesEnabled(e.target.checked)}
                    />
                    <span className="text-slate-200">Traces (OTLP)</span>
                  </label>
                </div>
              </div>

              <div className="flex justify-between">
                <button
                  type="button"
                  onClick={() => setWizardStep(1)}
                  className="px-4 py-2 rounded-xl bg-slate-800 text-slate-300 cursor-pointer"
                >
                  ← Back
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-5 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold cursor-pointer"
                >
                  {submitting ? 'Generating Credentials...' : 'Enroll Application & Generate Token'}
                </button>
              </div>
            </form>
          )}

          {wizardStep === 3 && enrolledResult && (
            <div className="space-y-5 font-mono text-xs">
              <div className="p-4 rounded-xl bg-amber-950/30 border border-amber-500/40 text-amber-200 flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
                <div>
                  <div className="font-bold text-sm font-sans">Application Enrolled — Save Ingestion Token Now</div>
                  <p className="text-[11px] opacity-90 mt-0.5">{enrolledResult.token_warning}</p>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800">
                  <div className="text-[10px] text-slate-400">APPLICATION ID</div>
                  <div className="text-sm font-bold text-cyan-300 mt-1 flex items-center justify-between">
                    <span>{enrolledResult.application.app_uid}</span>
                    <button
                      onClick={() => copyText(enrolledResult.application.app_uid, 'Application ID')}
                      className="text-slate-400 hover:text-white cursor-pointer"
                    >
                      <Copy className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800">
                  <div className="text-[10px] text-slate-400">OTLP INGESTION ENDPOINT</div>
                  <div className="text-[11px] font-bold text-white mt-1 flex items-center justify-between gap-2 truncate">
                    <span className="truncate">{enrolledResult.otlp_ingestion_endpoint}</span>
                    <button
                      onClick={() => copyText(enrolledResult.otlp_ingestion_endpoint, 'OTLP Endpoint')}
                      className="text-slate-400 hover:text-white cursor-pointer shrink-0"
                    >
                      <Copy className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <div className="p-3.5 rounded-xl bg-slate-900 border border-emerald-500/40">
                  <div className="text-[10px] text-emerald-400">INGESTION TOKEN (SHOWN ONCE)</div>
                  <div className="text-[11px] font-bold text-emerald-300 mt-1 flex items-center justify-between gap-2">
                    <span className="truncate">{enrolledResult.ingestion_token}</span>
                    <button
                      onClick={() => copyText(enrolledResult.ingestion_token, 'Ingestion Token')}
                      className="text-emerald-300 hover:text-white cursor-pointer shrink-0"
                    >
                      <Copy className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
                  <div className="text-slate-300 font-bold flex items-center gap-2">
                    <Terminal className="w-4 h-4 text-cyan-400" />
                    1. Instrument {enrolledResult.application.technology} SDK
                  </div>
                  <pre className="text-[11px] text-cyan-200 overflow-x-auto leading-relaxed">
                    {enrolledResult.sdk_instructions.join('\n')}
                  </pre>
                </div>

                <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
                  <div className="text-slate-300 font-bold flex items-center justify-between">
                    <span className="flex items-center gap-2">
                      <FileCode2 className="w-4 h-4 text-cyan-400" />
                      2. Local OpenTelemetry Collector Config
                    </span>
                    <button
                      onClick={() => copyText(enrolledResult.otel_collector_config, 'Collector YAML')}
                      className="text-cyan-400 hover:text-cyan-300 text-[10px] cursor-pointer"
                    >
                      Copy YAML
                    </button>
                  </div>
                  <pre className="text-[10px] text-slate-300 overflow-x-auto max-h-48">
                    {enrolledResult.otel_collector_config}
                  </pre>
                </div>
              </div>

              <div className="flex items-center justify-between pt-2">
                <button
                  type="button"
                  onClick={handleTestConnection}
                  disabled={testingConn}
                  className="px-4 py-2 rounded-xl bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/40 font-bold flex items-center gap-2 cursor-pointer"
                >
                  <Zap className="w-4 h-4" />
                  {testingConn ? 'Sending OTLP Test...' : 'Test Connection (Send Sample OTLP Signal)'}
                </button>
                <button
                  type="button"
                  onClick={resetWizard}
                  className="px-5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-white cursor-pointer"
                >
                  Done
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Enrolled Applications Table */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-800/80 overflow-hidden shadow-sm">
        <div className="p-4 bg-slate-950/60 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-white">Organization Enrolled Applications</h3>
            <p className="text-xs text-slate-400 font-mono">
              Scoped by organization identity • Tokens stored as SHA-256 hashes only
            </p>
          </div>
          <Badge variant="neutral">{apps.length} ENROLLED</Badge>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/40 border-b border-slate-800 text-slate-400 uppercase text-[11px]">
              <tr>
                <th className="px-6 py-3.5">Application</th>
                <th className="px-6 py-3.5">App ID</th>
                <th className="px-6 py-3.5">Technology &amp; Env</th>
                <th className="px-6 py-3.5">Signals</th>
                <th className="px-6 py-3.5">Active Token</th>
                <th className="px-6 py-3.5">Status</th>
                <th className="px-6 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {apps.map((appRec) => (
                <tr key={appRec.app_uid} className="hover:bg-slate-800/30 transition-colors">
                  <td className="px-6 py-4 font-sans">
                    <div className="font-semibold text-white">{appRec.name}</div>
                    {appRec.description && (
                      <div className="text-[11px] text-slate-400 truncate max-w-xs">{appRec.description}</div>
                    )}
                  </td>
                  <td className="px-6 py-4 text-cyan-300 font-bold">{appRec.app_uid}</td>
                  <td className="px-6 py-4">
                    <div className="text-slate-200">{appRec.technology}</div>
                    <div className="text-[10px] text-slate-400">{appRec.environment}</div>
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex gap-1 text-[10px]">
                      {appRec.metrics_enabled && (
                        <span className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300">Metrics</span>
                      )}
                      {appRec.logs_enabled && (
                        <span className="px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300">Logs</span>
                      )}
                      {appRec.traces_enabled && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">Traces</span>
                      )}
                    </div>
                  </td>
                  <td className="px-6 py-4 text-slate-400">
                    {appRec.active_credential ? (
                      <span className="text-emerald-300">{appRec.active_credential.token_prefix}</span>
                    ) : (
                      <span className="text-rose-400">REVOKED</span>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <Badge variant={appRec.status === 'connected' ? 'success' : 'warning'}>
                      {appRec.status === 'connected' ? 'CONNECTED' : 'PENDING'}
                    </Badge>
                    <div className="text-[10px] text-slate-500 mt-1">
                      {appRec.ingested_signals_count} signals
                    </div>
                  </td>
                  <td className="px-6 py-4 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button
                        onClick={() => handleInspectTelemetry(appRec)}
                        className="px-2.5 py-1 rounded bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-300 border border-cyan-500/30 cursor-pointer"
                      >
                        Telemetry
                      </button>
                      <button
                        onClick={() => handleRotateToken(appRec.app_uid)}
                        className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-amber-300 border border-slate-700 cursor-pointer"
                        title="Rotate Ingestion Token"
                      >
                        Rotate
                      </button>
                      <button
                        onClick={() => handleRevoke(appRec.app_uid)}
                        className="px-2.5 py-1 rounded bg-rose-500/15 hover:bg-rose-500/25 text-rose-300 border border-rose-500/30 cursor-pointer"
                        title="Revoke Token"
                      >
                        Revoke
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {!loading && apps.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center text-slate-500">
                    No applications enrolled yet. Click &quot;Register Application&quot; above to generate your first App ID &amp; OTLP Ingestion Token.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Telemetry Inspector Modal */}
      {inspectApp && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0f172a] border border-slate-700 rounded-2xl max-w-2xl w-full p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div>
                <h3 className="text-base font-bold text-white">
                  {inspectApp.name} ({inspectApp.app_uid})
                </h3>
                <p className="text-xs text-slate-400 font-mono">Tenant-isolated OTLP Signals</p>
              </div>
              <button onClick={() => setInspectApp(null)} className="text-slate-400 hover:text-white cursor-pointer">
                ✕
              </button>
            </div>
            {inspectData ? (
              <div className="space-y-3 max-h-96 overflow-y-auto font-mono text-xs">
                <div className="text-slate-300 font-semibold">Recent Ingested Signals ({inspectData.signals.length}):</div>
                {inspectData.signals.map((s: any) => (
                  <div key={s.id} className="p-3 rounded-xl bg-slate-900 border border-slate-800 space-y-1">
                    <div className="flex justify-between">
                      <Badge variant="info">{s.signal_type.toUpperCase()}</Badge>
                      <span className="text-[10px] text-slate-400">{new Date(s.timestamp).toLocaleString()}</span>
                    </div>
                    <pre className="text-[10px] text-slate-300 overflow-x-auto">
                      {JSON.stringify(s.payload, null, 2)}
                    </pre>
                  </div>
                ))}
                {inspectData.signals.length === 0 && (
                  <div className="py-8 text-center text-slate-500">No OTLP signals ingested yet for this application.</div>
                )}
              </div>
            ) : (
              <div className="py-8 text-center text-slate-400 text-xs font-mono">Loading telemetry...</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
