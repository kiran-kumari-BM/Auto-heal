import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ShieldCheck,
  Building2,
  Mail,
  Lock,
  Globe,
  Plus,
  Trash2,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface WebsiteDraft {
  name: string;
  metrics_url: string;
  environment: string;
  memory_limit_mb: number;
}

export const Signup: React.FC = () => {
  const { signup } = useAuth();
  const navigate = useNavigate();

  const [step, setStep] = useState<1 | 2>(1);
  const [companyName, setCompanyName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // Deployed Websites registered immediately during Company Onboarding
  const [websites, setWebsites] = useState<WebsiteDraft[]>([
    { name: '', metrics_url: '', environment: 'production', memory_limit_mb: 512 },
  ]);

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleNextStep = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!companyName.trim() || !email.trim() || password.length < 6) {
      setError('Please enter company name, valid email, and a password (min 6 chars).');
      return;
    }
    setStep(2);
  };

  const addWebsiteRow = () => {
    setWebsites((prev) => [
      ...prev,
      { name: '', metrics_url: '', environment: 'production', memory_limit_mb: 512 },
    ]);
  };

  const removeWebsiteRow = (idx: number) => {
    setWebsites((prev) => prev.filter((_, i) => i !== idx));
  };

  const updateWebsiteRow = (idx: number, field: keyof WebsiteDraft, value: string | number) => {
    setWebsites((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row))
    );
  };

  const handleCompleteRegistration = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const validWebsites = websites.filter(
        (w) => w.name.trim().length > 0 && w.metrics_url.trim().length > 0
      );
      await signup({
        company_name: companyName.trim(),
        email: email.trim(),
        password,
        websites: validWebsites,
      });
      navigate('/infrastructure');
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Registration failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#060911] text-slate-200 flex items-center justify-center p-4 py-10">
      <div className="max-w-2xl w-full space-y-6">
        {/* Header */}
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-cyan-600 to-blue-500 flex items-center justify-center shadow-lg shadow-cyan-500/20 mx-auto">
            <ShieldCheck className="w-7 h-7 text-white" />
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">
            Register Your Company on Auto<span className="text-cyan-400">Heal</span>
          </h1>
          <p className="text-xs text-slate-400 font-mono">
            Onboard your organization and connect your Prometheus-embedded deployed websites
          </p>
        </div>

        {/* Step Indicator */}
        <div className="flex items-center justify-center gap-4 text-xs font-mono">
          <div
            className={`flex items-center gap-2 px-3 py-1.5 rounded-full border ${
              step === 1
                ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40'
                : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
            }`}
          >
            {step > 1 ? <CheckCircle2 className="w-3.5 h-3.5" /> : <span>1.</span>}
            Company Account
          </div>
          <div className="w-8 h-px bg-slate-800" />
          <div
            className={`flex items-center gap-2 px-3 py-1.5 rounded-full border ${
              step === 2
                ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40'
                : 'bg-slate-900 text-slate-500 border-slate-800'
            }`}
          >
            <span>2.</span>
            Register Deployed Websites
          </div>
        </div>

        {/* Card */}
        <div className="p-6 rounded-2xl bg-[#0b1120] border border-slate-800/80 shadow-2xl space-y-5">
          {error && (
            <div className="p-3 rounded-xl bg-rose-950/30 border border-rose-500/40 text-rose-300 text-xs font-mono flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {step === 1 ? (
            <form onSubmit={handleNextStep} className="space-y-4 font-mono text-xs">
              <div>
                <label className="block text-slate-400 mb-1.5">Company / Organization Name</label>
                <div className="relative">
                  <Building2 className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    required
                    placeholder="e.g. Acme Cloud Corp"
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-900/80 border border-slate-700/80 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1.5">Admin Work Email</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    placeholder="sre@acmecorp.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-900/80 border border-slate-700/80 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1.5">Password (min 6 characters)</label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    minLength={6}
                    placeholder="••••••••"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-900/80 border border-slate-700/80 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-cyan-500/20 cursor-pointer transition-all font-sans"
              >
                Next: Register Deployed Websites
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          ) : (
            <form onSubmit={handleCompleteRegistration} className="space-y-5">
              <div className="p-3.5 rounded-xl bg-cyan-950/30 border border-cyan-500/30 text-xs flex items-start gap-3">
                <Globe className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
                <div className="text-slate-300 leading-relaxed">
                  Register your deployed websites that expose Prometheus <code>/metrics</code> endpoints. AutoHeal will immediately scrape their telemetry, connect them to Prometheus, and enable alerting &amp; diagnosis as soon as your account is created.
                </div>
              </div>

              <div className="space-y-3 font-mono text-xs">
                {websites.map((site, idx) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 space-y-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-cyan-300 font-bold">Website #{idx + 1}</span>
                      {websites.length > 1 && (
                        <button
                          type="button"
                          onClick={() => removeWebsiteRow(idx)}
                          className="text-rose-400 hover:text-rose-300 p-1 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      <div>
                        <label className="block text-[10px] text-slate-400 mb-1">Website / App Name</label>
                        <input
                          type="text"
                          placeholder="e.g. website-1-api"
                          value={site.name}
                          onChange={(e) => updateWebsiteRow(idx, 'name', e.target.value)}
                          className="w-full px-3 py-2 rounded-lg bg-slate-800/80 border border-slate-700 text-slate-200 focus:outline-none focus:border-cyan-500"
                        />
                      </div>

                      <div className="sm:col-span-2">
                        <label className="block text-[10px] text-slate-400 mb-1">Prometheus /metrics URL</label>
                        <input
                          type="url"
                          placeholder="https://site1.company.com/metrics"
                          value={site.metrics_url}
                          onChange={(e) => updateWebsiteRow(idx, 'metrics_url', e.target.value)}
                          className="w-full px-3 py-2 rounded-lg bg-slate-800/80 border border-slate-700 text-slate-200 focus:outline-none focus:border-cyan-500"
                        />
                      </div>
                    </div>
                  </div>
                ))}

                <button
                  type="button"
                  onClick={addWebsiteRow}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-300 border border-slate-700 text-xs cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add Another Website
                </button>
              </div>

              <div className="flex items-center justify-between gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setStep(1)}
                  className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-mono cursor-pointer"
                >
                  ← Back
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-cyan-500/20 cursor-pointer disabled:opacity-50 transition-all"
                >
                  {submitting ? 'Registering Company & Websites...' : 'Complete Registration & Launch Dashboard'}
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </form>
          )}

          <div className="pt-3 border-t border-slate-800/80 text-center text-xs text-slate-400">
            Already registered?{' '}
            <Link to="/login" className="text-cyan-400 hover:text-cyan-300 font-semibold">
              Sign in here →
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
