import React from 'react';
import { useAuth } from '../contexts/AuthContext';
import { Coins, RefreshCw, LogOut } from 'lucide-react';

interface NavbarProps {
  onToggleSidebar?: () => void;
}

export const Navbar: React.FC<NavbarProps> = () => {
  const { user, logout, refreshUser } = useAuth();
  const [isRefreshing, setIsRefreshing] = React.useState(false);

  const handleRefreshCredits = async () => {
    setIsRefreshing(true);
    await refreshUser();
    setTimeout(() => setIsRefreshing(false), 500);
  };

  const initial = (user?.full_name || user?.email || '?')[0].toUpperCase();

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-white/5 bg-ink-950/80 px-6 backdrop-blur-xl">
      <div className="flex items-center gap-3">
        <div className="logo-mark !h-8 !w-8 !rounded-lg !text-sm">V</div>
        <span className="text-[15px] font-semibold tracking-tight text-white">VoiceVerse</span>
      </div>

      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs font-medium text-slate-200">
          <Coins className="h-3.5 w-3.5 text-amber-300" />
          <span>{user ? user.available_credits.toLocaleString() : '—'} credits</span>
          <button onClick={handleRefreshCredits} title="Refresh balance" className="text-slate-500 transition hover:text-slate-200">
            <RefreshCw className={`h-3 w-3 ${isRefreshing ? 'animate-spin' : ''}`} />
          </button>
        </div>

        <div className="flex items-center gap-2.5 border-l border-white/10 pl-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-fuchsia-500 text-xs font-semibold text-white ring-1 ring-white/20">
            {initial}
          </div>
          <div className="hidden text-left sm:block">
            <div className="max-w-[140px] truncate text-xs font-medium text-slate-100">{user?.full_name || user?.email}</div>
            <div className="max-w-[140px] truncate text-[10px] text-slate-500">{user?.email}</div>
          </div>
          <button onClick={logout} title="Sign out" className="ml-1 rounded-lg p-1.5 text-slate-500 transition hover:bg-white/5 hover:text-red-300">
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>
  );
};
