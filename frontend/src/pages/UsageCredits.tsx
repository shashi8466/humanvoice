import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { CreditsData, UsageMetrics } from '../types';
import { Coins, CheckCircle, Zap, TrendingUp, Sparkles } from 'lucide-react';

export const UsageCredits: React.FC = () => {
  const [credits, setCredits] = useState<CreditsData | null>(null);
  const [usage, setUsage] = useState<UsageMetrics | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadCredits();
  }, []);

  const loadCredits = async () => {
    try {
      setLoading(true);
      const [c, u] = await Promise.all([api.getCredits(), api.getUsage()]);
      setCredits(c);
      setUsage(u);
    } catch (err) {
      console.error('Failed to load credit metrics:', err);
    } finally {
      setLoading(false);
    }
  };

  const used = credits?.used_credits || 0;
  const available = credits?.available_credits || 5000;
  const total = used + available;
  const percentageUsed = total > 0 ? Math.round((used / total) * 100) : 0;

  return (
    <div className="space-y-8 animate-fadeIn max-w-4xl mx-auto">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
          <Coins className="w-6 h-6 text-amber-400" />
          Usage & Credits
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Monitor your plan allocation, generation credit balance, and usage across audio & video tasks.
        </p>
      </div>

      {/* Credit Balance Card */}
      <div className="bg-gradient-to-tr from-slate-900 to-slate-950 border border-slate-800 rounded-3xl p-8 shadow-2xl relative overflow-hidden">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-6">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-amber-400 mb-1 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" />
              Active Tier: {credits?.tier?.toUpperCase() || 'STUDIO PRO'}
            </div>
            <div className="text-4xl font-extrabold text-white mt-1">
              {available.toLocaleString()} <span className="text-base text-slate-400 font-normal">credits available</span>
            </div>
            <p className="text-xs text-slate-400 mt-2">
              All saved voice profiles feature unlimited reusability without repeating the cloning process.
            </p>
          </div>

          <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-center sm:text-right">
            <div className="text-xs text-slate-400">Total Allotted</div>
            <div className="text-xl font-bold text-slate-100">{total.toLocaleString()} Credits</div>
            <div className="text-[11px] text-amber-400 font-medium mt-1">{used.toLocaleString()} Credits Consumed</div>
          </div>
        </div>

        {/* Progress Bar */}
        <div className="mt-8 space-y-2">
          <div className="flex justify-between text-xs text-slate-400">
            <span>Quota Consumption</span>
            <span className="font-mono text-slate-200 font-bold">{percentageUsed}% used</span>
          </div>
          <div className="w-full h-3 bg-slate-950 rounded-full overflow-hidden p-0.5 border border-slate-800">
            <div
              className="h-full bg-gradient-to-r from-brand-600 via-amber-500 to-emerald-500 rounded-full transition-all duration-500"
              style={{ width: `${Math.min(100, Math.max(2, percentageUsed))}%` }}
            />
          </div>
        </div>
      </div>

      {/* Credit Cost Matrix */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <h3 className="text-sm font-bold text-slate-200">Standard Action Rates</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-1">
            <div className="font-bold text-brand-400">Voice Profile Enrollment</div>
            <div className="text-base font-extrabold text-white">100 Credits</div>
            <div className="text-[10px] text-slate-400">One-time per saved voice identity</div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-1">
            <div className="font-bold text-brand-400">Text-to-Speech</div>
            <div className="text-base font-extrabold text-white">1 Credit / 10 chars</div>
            <div className="text-[10px] text-slate-400">Telugu, English, Hindi, etc.</div>
          </div>

          <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800 space-y-1">
            <div className="font-bold text-brand-400">Video Dubbing / Replacement</div>
            <div className="text-base font-extrabold text-white">50 Credits</div>
            <div className="text-[10px] text-slate-400">Includes audio sync and MP4 export</div>
          </div>
        </div>
      </div>
    </div>
  );
};

