import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../services/api';
import { User as UserIcon, CheckCircle2, AlertCircle, ShieldCheck } from 'lucide-react';

/** Edit your own display name, email and password. Available to every signed-in user. */
export const AccountCard: React.FC = () => {
  const { user, isAdmin, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [email, setEmail] = useState(user?.email || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);
    try {
      await api.updateMe({
        full_name: fullName,
        email,
        current_password: currentPassword || undefined,
        new_password: newPassword || undefined,
      });
      await refreshUser();
      setCurrentPassword('');
      setNewPassword('');
      setFeedback({ ok: true, text: 'Account updated.' });
    } catch (err: any) {
      setFeedback({ ok: false, text: err.message || 'Could not update your account.' });
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={save} className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-5">
      <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
        <UserIcon className="w-4 h-4 text-brand-300" />
        My account
        {isAdmin && (
          <span className="ml-1 inline-flex items-center gap-1 rounded-md bg-brand-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-brand-300">
            <ShieldCheck className="h-3 w-3" /> Admin
          </span>
        )}
      </h3>

      {feedback && (
        <div role="status" className={`flex items-start gap-2 rounded-xl border p-3 text-xs ${feedback.ok ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200' : 'border-red-500/30 bg-red-500/10 text-red-200'}`}>
          {feedback.ok ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertCircle className="h-4 w-4 shrink-0" />}
          <span>{feedback.text}</span>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="field-label" htmlFor="acc-name">Display name</label>
          <input id="acc-name" className="field-input" value={fullName} onChange={(e) => setFullName(e.target.value)} />
        </div>
        <div>
          <label className="field-label" htmlFor="acc-email">Email</label>
          <input id="acc-email" type="email" className="field-input" value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <label className="field-label" htmlFor="acc-new">New password</label>
          <input id="acc-new" type="password" autoComplete="new-password" minLength={6} className="field-input"
            placeholder="Leave blank to keep current" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
        </div>
        <div>
          <label className="field-label" htmlFor="acc-cur">Current password</label>
          <input id="acc-cur" type="password" autoComplete="current-password" className="field-input"
            placeholder="Required to change email or password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
        </div>
      </div>

      <button type="submit" disabled={saving} className="btn-primary !py-2.5">
        {saving ? 'Saving…' : 'Save changes'}
      </button>
    </form>
  );
};
