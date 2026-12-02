import React, { useEffect, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../services/api';
import {
  LayoutDashboard,
  Mic2,
  PlusCircle,
  Volume2,
  Video,
  Music,
  Film,
  Coins,
  Settings,
} from 'lucide-react';

interface SidebarProps {
  currentTab: string;
  onSelectTab: (tab: string) => void;
}

const GROUPS = [
  {
    label: 'Studio',
    items: [
      { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { id: 'create-voice', label: 'Create Voice', icon: PlusCircle },
      { id: 'voices', label: 'My Voices', icon: Mic2 },
    ],
  },
  {
    label: 'Create',
    items: [
      { id: 'tts', label: 'Text to Speech', icon: Volume2 },
      { id: 'video', label: 'Video Voiceover', icon: Video },
    ],
  },
  {
    label: 'Library',
    items: [
      { id: 'audio-library', label: 'Audio', icon: Music },
      { id: 'video-library', label: 'Video', icon: Film },
    ],
  },
  {
    label: 'Account',
    items: [
      { id: 'credits', label: 'Usage & Credits', icon: Coins },
      { id: 'settings', label: 'Settings', icon: Settings },
    ],
  },
];

const PROVIDER_LABEL: Record<string, string> = {
  omnivoice: 'OmniVoice (local)',
  elevenlabs: 'ElevenLabs',
};

export const Sidebar: React.FC<SidebarProps> = ({ currentTab, onSelectTab }) => {
  const [provider, setProvider] = useState<string | null>(null);

  const { isAdmin } = useAuth();

  useEffect(() => {
    if (!isAdmin) return;
    api.getSettings().then((c) => setProvider(c.provider)).catch(() => setProvider(null));
  }, [isAdmin]);

  return (
    <aside className="w-60 shrink-0 border-r border-white/5 bg-ink-900/60 backdrop-blur flex flex-col min-h-[calc(100vh-4rem)] p-4 select-none">
      <nav className="flex-1 space-y-6">
        {GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
              {group.label}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = currentTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => onSelectTab(item.id)}
                    className={`group relative flex w-full items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition ${
                      active
                        ? 'bg-brand-500/15 text-white ring-1 ring-inset ring-brand-400/25'
                        : 'text-slate-400 hover:bg-white/5 hover:text-slate-100'
                    }`}
                  >
                    {active && <span className="absolute -left-4 h-5 w-1 rounded-r bg-brand-400" />}
                    <Icon className={`h-4 w-4 ${active ? 'text-brand-300' : 'text-slate-500 group-hover:text-slate-300'}`} />
                    {item.label}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      {isAdmin && (
      <div className="mt-6 rounded-xl border border-white/8 bg-white/[0.03] p-3.5">
        <div className="flex items-center gap-2 text-[11px] font-medium text-slate-300">
          <span className={`h-1.5 w-1.5 rounded-full ${provider ? 'bg-emerald-400' : 'bg-slate-600'}`} />
          Voice engine
        </div>
        <div className="mt-1 text-xs text-brand-300">
          {provider ? PROVIDER_LABEL[provider] || provider : 'Checking…'}
        </div>
        <div className="mt-1 text-[10px] text-slate-500">Telugu · Hindi · English</div>
      </div>
      )}
    </aside>
  );
};
