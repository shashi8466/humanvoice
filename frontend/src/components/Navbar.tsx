import React from 'react';
import { useAuth } from '../contexts/AuthContext';
import { Coins, User as UserIcon, RefreshCw, LogOut } from 'lucide-react';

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

  return (
    <header className="h-16 border-b border-slate-800 bg-slate-950/80 backdrop-blur-md px-6 flex items-center justify-between sticky top-0 z-30">
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-brand-600 to-fuchsia-500 flex items-center justify-center shadow-lg shadow-brand-500/25">
          <span className="font-extrabold text-white text-base">V</span>
        </div>
        <div>
          <span className="font-bold text-slate-100 text-base tracking-tight">VoiceVerse</span>
          <span className="ml-1.5 px-1.5 py-0.5 text-[10px] font-bold rounded-md bg-brand-500/10 text-brand-400 border border-brand-500/20">
            STUDIO PRO
          </span>
        </div>
      </div>

      <div className="flex items-center gap-4">
        {/* Credits Pill */}
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-200">
          <Coins className="w-4 h-4 text-amber-400" />
          <span>{user?.available_credits?.toLocaleString() ?? 5000} Credits</span>
          <button
            onClick={handleRefreshCredits}
            title="Refresh balance"
            className="text-slate-400 hover:text-slate-200 transition"
          >
            <RefreshCw className={`w-3 h-3 ${isRefreshing ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {/* User Profile */}
        <div className="flex items-center gap-2.5 pl-2 border-l border-slate-800">
          <div className="w-8 h-8 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-slate-300 font-bold text-xs">
            {user?.full_name ? user.full_name[0].toUpperCase() : <UserIcon className="w-4 h-4" />}
          </div>
          <div className="hidden sm:block text-left">
            <div className="text-xs font-semibold text-slate-200 truncate max-w-[120px]">
              {user?.full_name || user?.email}
            </div>
            <div className="text-[10px] text-slate-400 truncate max-w-[120px]">{user?.email}</div>
          </div>

          <button
            onClick={logout}
            title="Log out"
            className="p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-slate-900 transition ml-1"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
};

