import React from 'react';
import { AuthLayout } from '../components/AuthLayout';
import { ArrowLeft, Info } from 'lucide-react';

interface ForgotPasswordProps {
  onBackToLogin: () => void;
}

export const ForgotPassword: React.FC<ForgotPasswordProps> = ({ onBackToLogin }) => (
  <AuthLayout
    title="Reset your password"
    subtitle="Password recovery by email is not set up on this server."
    footer={
      <button onClick={onBackToLogin} className="inline-flex items-center gap-1.5 font-medium text-brand-300 hover:text-brand-200">
        <ArrowLeft className="h-4 w-4" /> Back to sign in
      </button>
    }
  >
    <div className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/[0.03] p-4 text-sm text-slate-300 leading-relaxed">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-300" />
      <span>
        No email service is connected, so a reset link cannot be sent. If you forgot your password, ask the
        administrator of this workspace to reset it, or create a new account with a different email.
      </span>
    </div>
  </AuthLayout>
);
