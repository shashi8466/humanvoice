import React, { useEffect, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../services/api';
import { VoiceProfile, AudioGeneration, VideoProject, UsageMetrics } from '../types';
import { Mic, Volume2, Video, Coins, ArrowRight, Sparkles, CheckCircle2 } from 'lucide-react';
import { AudioPlayer } from '../components/AudioPlayer';

interface DashboardProps {
  onNavigate: (tab: string, meta?: any) => void;
}

export const Dashboard: React.FC<DashboardProps> = ({ onNavigate }) => {
  const { user } = useAuth();
  const [metrics, setMetrics] = useState<UsageMetrics | null>(null);
  const [recentVoices, setRecentVoices] = useState<VoiceProfile[]>([]);
  const [recentAudio, setRecentAudio] = useState<AudioGeneration[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDashboardData();
  }, []);

  const loadDashboardData = async () => {
    try {
      setLoading(true);
      const [u, v, a] = await Promise.all([
        api.getUsage(),
        api.listVoices(),
        api.getTTSHistory(),
      ]);
      setMetrics(u);
      setRecentVoices(v.slice(0, 3));
      setRecentAudio(a.slice(0, 3));
    } catch (err) {
      console.error('Failed to load dashboard data:', err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Welcome Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-brand-950 via-slate-900 to-slate-900 border border-brand-500/20 p-8 shadow-2xl">
        <div className="relative z-10 max-w-2xl">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-brand-500/10 border border-brand-500/20 text-brand-400 text-xs font-semibold mb-3">
            <Sparkles className="w-3.5 h-3.5" />
            ONE SAVED VOICE PROFILE → MULTILINGUAL GENERATION
          </div>
          <h1 className="text-3xl font-extrabold text-white tracking-tight sm:text-4xl">
            Welcome back, {user?.full_name || 'Creator'}
          </h1>
          <p className="mt-2 text-sm text-slate-300 leading-relaxed">
            Synthesize authentic speech in Telugu, English, Hindi, and more without repeatedly cloning your voice. Upload or dub videos with automated timeline alignment.
          </p>

          <div className="mt-6 flex flex-wrap gap-3">
            <button
              onClick={() => onNavigate('create-voice')}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-lg shadow-brand-600/30 transition transform hover:-translate-y-0.5"
            >
              <Mic className="w-4 h-4" />
              Enroll New Voice
            </button>
            <button
              onClick={() => onNavigate('tts')}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-semibold transition"
            >
              <Volume2 className="w-4 h-4 text-brand-400" />
              Generate Speech
            </button>
            <button
              onClick={() => onNavigate('video')}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-semibold transition"
            >
              <Video className="w-4 h-4 text-fuchsia-400" />
              Dub Video
            </button>
          </div>
        </div>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Available Credits</span>
            <div className="p-2 rounded-xl bg-amber-500/10 text-amber-400">
              <Coins className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-2 text-2xl font-extrabold text-white">
            {metrics?.available_credits?.toLocaleString() ?? user?.available_credits?.toLocaleString() ?? 5000}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Subject to active plan</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Saved Voices</span>
            <div className="p-2 rounded-xl bg-brand-500/10 text-brand-400">
              <Mic className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-2 text-2xl font-extrabold text-white">
            {metrics?.voices_count ?? recentVoices.length}
          </div>
          <div className="mt-1 text-[11px] text-emerald-400 flex items-center gap-1">
            <CheckCircle2 className="w-3 h-3" /> Ready for Multilingual
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Audio Generated</span>
            <div className="p-2 rounded-xl bg-blue-500/10 text-blue-400">
              <Volume2 className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-2 text-2xl font-extrabold text-white">
            {metrics?.audio_generations_count ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Telugu, English, Hindi</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Video Projects</span>
            <div className="p-2 rounded-xl bg-fuchsia-500/10 text-fuchsia-400">
              <Video className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-2 text-2xl font-extrabold text-white">
            {metrics?.video_projects_count ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Voiceover & Dubbed MP4s</div>
        </div>
      </div>

      {/* Active Voices and Recent TTS Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Saved Voices Widget */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-100">Saved Voice Profiles</h3>
              <p className="text-xs text-slate-400">Reusable voices across all languages</p>
            </div>
            <button
              onClick={() => onNavigate('voices')}
              className="text-xs text-brand-400 hover:text-brand-300 font-semibold flex items-center gap-1 transition"
            >
              View All <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {recentVoices.length === 0 ? (
            <div className="my-auto py-10 text-center text-slate-500 text-xs">
              No saved voice profiles yet.{' '}
              <button
                onClick={() => onNavigate('create-voice')}
                className="text-brand-400 hover:underline font-semibold"
              >
                Create your first voice
              </button>
            </div>
          ) : (
            <div className="space-y-3 flex-1">
              {recentVoices.map((voice) => (
                <div
                  key={voice.id}
                  className="flex items-center justify-between p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 hover:border-slate-700 transition"
                >
                  <div className="flex items-center gap-3">
                    <img
                      src={voice.avatar_url || `https://api.dicebear.com/7.x/bottts/svg?seed=${voice.voice_name}`}
                      alt={voice.voice_name}
                      className="w-10 h-10 rounded-full bg-slate-800 border border-slate-700"
                    />
                    <div>
                      <div className="text-xs font-bold text-slate-200">{voice.voice_name}</div>
                      <div className="flex items-center gap-1.5 mt-1">
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-brand-500/10 text-brand-400 border border-brand-500/20 font-mono">
                          {voice.provider.toUpperCase()}
                        </span>
                        <span className="text-[10px] text-slate-400">
                          Telugu, English, Hindi supported
                        </span>
                      </div>
                    </div>
                  </div>

                  <button
                    onClick={() => onNavigate('tts', { voiceId: voice.id })}
                    className="px-3 py-1.5 rounded-lg bg-brand-600/80 hover:bg-brand-600 text-white text-[11px] font-semibold transition"
                  >
                    Generate Speech
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent Generations Widget */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-slate-100">Recent Generated Audio</h3>
              <p className="text-xs text-slate-400">Play or download outputs</p>
            </div>
            <button
              onClick={() => onNavigate('audio-library')}
              className="text-xs text-brand-400 hover:text-brand-300 font-semibold flex items-center gap-1 transition"
            >
              Audio Library <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {recentAudio.length === 0 ? (
            <div className="my-auto py-10 text-center text-slate-500 text-xs">
              No audio generated yet.{' '}
              <button
                onClick={() => onNavigate('tts')}
                className="text-brand-400 hover:underline font-semibold"
              >
                Synthesize your first script
              </button>
            </div>
          ) : (
            <div className="space-y-4 flex-1">
              {recentAudio.map((audio) => (
                <AudioPlayer
                  key={audio.id}
                  src={audio.audio_url}
                  title={audio.title}
                  subtitle={`${audio.voice_name} • ${audio.language.toUpperCase()} • ${audio.duration.toFixed(1)}s`}
                  duration={audio.duration}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

