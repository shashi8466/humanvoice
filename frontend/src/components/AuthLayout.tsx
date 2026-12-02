import React from 'react';
import { AudioWaveform, Languages, ShieldCheck, Clapperboard } from 'lucide-react';

const FEATURES = [
  { icon: AudioWaveform, title: 'Your real voice', text: 'Clone from a recording and hear it back, tone and accent preserved.' },
  { icon: Languages, title: 'Telugu · Hindi · English', text: 'Speak any script in any supported language with the same voice.' },
  { icon: Clapperboard, title: 'Video voiceover', text: 'Replace the narration, keep the music, export a finished MP4.' },
  { icon: ShieldCheck, title: 'Private by default', text: 'Your voices and projects belong to your account only.' },
];

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

export const AuthLayout: React.FC<AuthLayoutProps> = ({ title, subtitle, children, footer }) => (
  <div className="min-h-screen grid lg:grid-cols-2 bg-ink-950 text-slate-100">
    {/* Brand panel */}
    <aside className="relative hidden lg:flex flex-col justify-between p-12 overflow-hidden border-r border-white/5 bg-mesh">
      <div className="flex items-center gap-3">
        <div className="logo-mark">V</div>
        <span className="text-lg font-semibold tracking-tight">VoiceVerse</span>
      </div>

      <div className="max-w-md">
        <h1 className="text-4xl font-semibold tracking-tight leading-[1.15] text-white">
          Give every video <span className="text-gradient">your own voice.</span>
        </h1>
        <p className="mt-4 text-sm text-slate-400 leading-relaxed">
          A studio for cloning a voice from a real recording and using it for speech and video voiceovers.
        </p>
        <ul className="mt-10 space-y-5">
          {FEATURES.map(({ icon: Icon, title: t, text }) => (
            <li key={t} className="flex gap-4">
              <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/5 ring-1 ring-white/10">
                <Icon className="h-4 w-4 text-brand-300" />
              </span>
              <div>
                <div className="text-sm font-medium text-slate-100">{t}</div>
                <div className="text-xs text-slate-400 leading-relaxed">{text}</div>
              </div>
            </li>
          ))}
        </ul>
      </div>

      <div className="text-[11px] text-slate-500">© {new Date().getFullYear()} VoiceVerse AI</div>
    </aside>

    {/* Form panel */}
    <main className="flex items-center justify-center p-6 sm:p-10">
      <div className="w-full max-w-[400px] animate-fadeIn">
        <div className="lg:hidden flex items-center gap-3 mb-8">
          <div className="logo-mark">V</div>
          <span className="text-lg font-semibold tracking-tight">VoiceVerse</span>
        </div>
        <h2 className="text-2xl font-semibold tracking-tight text-white">{title}</h2>
        <p className="mt-1.5 text-sm text-slate-400">{subtitle}</p>
        <div className="mt-8">{children}</div>
        {footer && <div className="mt-6 text-center text-sm text-slate-400">{footer}</div>}
      </div>
    </main>
  </div>
);
