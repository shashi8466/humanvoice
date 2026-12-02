import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { AuthLayout } from '../components/AuthLayout';
import { AlertCircle, ArrowRight, Lock, Mail, User, Eye, EyeOff } from 'lucide-react';

interface RegisterProps {
  onSwitchToLogin: () => void;
}

export const Register: React.FC<RegisterProps> = ({ onSwitchToLogin }) => {
  const { register } = useAuth();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) return;
    if (password.length < 8) {
      setError('Use a password of at least 8 characters.');
      return;
    }
    try {
      setLoading(true);
      setError(null);
      await register(email.trim(), password, fullName.trim());
    } catch (err: any) {
      setError(err.message || 'Registration failed. Please try another email.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Start cloning voices and voicing videos."
      footer={
        <>
          Already have an account?{' '}
          <button onClick={onSwitchToLogin} className="font-medium text-brand-300 hover:text-brand-200">
            Sign in
          </button>
        </>
      }
    >
      {error && (
        <div role="alert" className="mb-5 flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 text-sm text-red-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <label className="field-label" htmlFor="reg-name">Full name</label>
          <div className="relative">
            <User className="field-icon" />
            <input id="reg-name" type="text" required autoComplete="name" value={fullName}
              onChange={(e) => setFullName(e.target.value)} placeholder="Your name" className="field-input pl-10" />
          </div>
        </div>

        <div>
          <label className="field-label" htmlFor="reg-email">Email</label>
          <div className="relative">
            <Mail className="field-icon" />
            <input id="reg-email" type="email" required autoComplete="email" value={email}
              onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className="field-input pl-10" />
          </div>
        </div>

        <div>
          <label className="field-label" htmlFor="reg-password">Password</label>
          <div className="relative">
            <Lock className="field-icon" />
            <input id="reg-password" type={showPassword ? 'text' : 'password'} required minLength={8}
              autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters" className="field-input pl-10 pr-10" />
            <button type="button" onClick={() => setShowPassword((s) => !s)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300">
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </div>

        <button type="submit" disabled={loading} className="btn-primary w-full">
          {loading ? (
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
          ) : (
            <>
              Create account
              <ArrowRight className="h-4 w-4" />
            </>
          )}
        </button>
      </form>
    </AuthLayout>
  );
};
