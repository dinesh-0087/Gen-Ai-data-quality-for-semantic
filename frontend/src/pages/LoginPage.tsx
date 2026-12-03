import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, Mail, User, ShieldCheck } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { Button, GlassCard, Badge } from '../components/ui/DesignSystem';

export const LoginPage: React.FC = () => {
  const { login, register } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState('ANALYST');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register({ email, password, full_name: fullName, role });
      }
      navigate('/dashboard');
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 sm:p-6">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-accent-blue text-white flex items-center justify-center font-semibold mx-auto shadow-glass">
            DQ
          </div>
          <h1 className="text-lg sm:text-xl font-semibold text-ink-900 leading-snug">
            Generative AI-Driven Data Quality Assessment for Semantic Web Applications
          </h1>
          <div className="flex justify-center gap-2">
            <Badge tone="blue">Private Storage & RLS</Badge>
            <Badge tone="lavender">Open-Source AI</Badge>
          </div>
        </div>

        <GlassCard className="p-6 sm:p-8">
          <div className="flex border-b border-matte-border mb-6">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError(null);
              }}
              className={`flex-1 pb-3 text-xs font-semibold border-b-2 transition-colors ${
                mode === 'login' ? 'border-accent-blue text-accent-blue' : 'border-transparent text-ink-500'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setError(null);
              }}
              className={`flex-1 pb-3 text-xs font-semibold border-b-2 transition-colors ${
                mode === 'register' ? 'border-accent-blue text-accent-blue' : 'border-transparent text-ink-500'
              }`}
            >
              Create Account
            </button>
          </div>

          {error && (
            <div className="mb-4 p-3 rounded-xl bg-status-danger-soft border border-status-danger/20 text-xs text-status-danger">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Full Name</label>
                <div className="relative">
                  <User className="w-4 h-4 text-ink-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Dr. A. Researcher"
                    className="w-full rounded-xl border border-matte-border bg-white/80 pl-9 pr-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-blue/30"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-ink-700 mb-1">Email</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-ink-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="analyst@semanticdq.local"
                  className="w-full rounded-xl border border-matte-border bg-white/80 pl-9 pr-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-blue/30"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-ink-700 mb-1">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-ink-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-xl border border-matte-border bg-white/80 pl-9 pr-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-blue/30"
                />
              </div>
            </div>

            {mode === 'register' && (
              <div>
                <label className="block text-xs font-medium text-ink-700 mb-1">Role</label>
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full rounded-xl border border-matte-border bg-white/80 px-3 py-2 text-sm text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-blue/30"
                >
                  <option value="ANALYST">Analyst</option>
                  <option value="DATA_STEWARD">Data Steward</option>
                  <option value="VIEWER">Viewer (Read-only)</option>
                </select>
              </div>
            )}

            <Button type="submit" isLoading={loading} className="w-full">
              {mode === 'login' ? 'Sign In' : 'Register & Sign In'}
            </Button>
          </form>

          <div className="mt-5 pt-4 border-t border-matte-border/70 text-[11px] text-ink-500 flex items-start gap-2">
            <ShieldCheck className="w-4 h-4 text-accent-blue shrink-0 mt-0.5" />
            <div>
              <p className="font-medium text-ink-700">Initial Seeded Accounts (change in Settings):</p>
              <p>Admin: <code>admin@semanticdq.local</code> / <code>Admin@1234</code></p>
              <p>Analyst: <code>analyst@semanticdq.local</code> / <code>Analyst@1234</code></p>
            </div>
          </div>
        </GlassCard>
      </div>
    </div>
  );
};
