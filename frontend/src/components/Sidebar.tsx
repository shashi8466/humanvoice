import React from 'react';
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

export const Sidebar: React.FC<SidebarProps> = ({ currentTab, onSelectTab }) => {
  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'voices', label: 'My Voices', icon: Mic2 },
    { id: 'create-voice', label: 'Create Voice', icon: PlusCircle, badge: 'Studio' },
    { id: 'tts', label: 'Text to Speech', icon: Volume2, highlight: true },
    { id: 'video', label: 'Video Voiceover', icon: Video, badge: 'Multilingual' },
    { id: 'audio-library', label: 'Audio Library', icon: Music },
    { id: 'video-library', label: 'Video Library', icon: Film },
    { id: 'credits', label: 'Usage & Credits', icon: Coins },
    { id: 'settings', label: 'Settings', icon: Settings },
  ];

  return (
    <aside className="w-64 border-r border-slate-800 bg-slate-950 flex flex-col shrink-0 min-h-[calc(100vh-4rem)] p-4 select-none">
      <div className="space-y-1.5 flex-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = currentTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl font-medium text-xs transition-all ${
                isActive
                  ? 'bg-gradient-to-r from-brand-600/90 to-brand-500/90 text-white shadow-md shadow-brand-600/20 font-semibold'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-slate-900/80'
              }`}
            >
              <div className="flex items-center gap-3">
                <Icon className={`w-4 h-4 ${isActive ? 'text-white' : item.highlight ? 'text-brand-400' : 'text-slate-400'}`} />
                <span>{item.label}</span>
              </div>
              {item.badge && (
                <span
                  className={`text-[9px] font-bold px-1.5 py-0.5 rounded-md uppercase tracking-wider ${
                    isActive
                      ? 'bg-white/20 text-white'
                      : 'bg-brand-500/10 text-brand-400 border border-brand-500/20'
                  }`}
                >
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Model banner at bottom */}
      <div className="mt-auto p-3.5 rounded-xl bg-slate-900/60 border border-slate-800/80 text-left">
        <div className="text-[11px] font-semibold text-slate-300">Model Engine</div>
        <div className="text-[10px] text-brand-400 font-mono mt-0.5">Eleven Multilingual v2</div>
        <div className="text-[10px] text-slate-500 mt-1">Telugu, English, Hindi + 14 Languages</div>
      </div>
    </aside>
  );
};

