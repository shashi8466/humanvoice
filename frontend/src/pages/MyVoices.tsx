import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { VoiceProfile, isUsableVoice } from '../types';
import {
  Mic2,
  Plus,
  Volume2,
  Video,
  Play,
  Trash2,
  Edit2,
  Check,
  X,
  Globe,
  Sparkles,
  AlertTriangle,
  RefreshCw,
  Zap,
  Activity,
} from 'lucide-react';
import { AudioPlayer } from '../components/AudioPlayer';
import { VoiceAccuracyPanel } from '../components/VoiceAccuracyPanel';

interface MyVoicesProps {
  onNavigate: (tab: string, meta?: any) => void;
  /** Set right after a voice is created: its Voice Match Check opens and runs automatically. */
  createdVoiceId?: string;
}

export const MyVoices: React.FC<MyVoicesProps> = ({ onNavigate, createdVoiceId }) => {
  const { isAdmin } = useAuth();
  const [checkVoiceId, setCheckVoiceId] = useState<string | null>(createdVoiceId || null);
  const [autoRunCheck, setAutoRunCheck] = useState<boolean>(!!createdVoiceId);
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [previewAudioUrl, setPreviewAudioUrl] = useState<string | null>(null);
  const [previewVoiceName, setPreviewVoiceName] = useState<string>('');
  const [previewMeta, setPreviewMeta] = useState<string | null>(null);
  const [previewingId, setPreviewingId] = useState<string | null>(null);
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notification, setNotification] = useState<string | null>(null);

  useEffect(() => {
    loadVoices();
  }, []);

  const loadVoices = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.listVoices();
      setVoices(data);
    } catch (err: any) {
      setError(err.message || 'Failed to load voices');
    } finally {
      setLoading(false);
    }
  };

  const handleStartRename = (voice: VoiceProfile) => {
    setEditingId(voice.id);
    setEditName(voice.voice_name);
  };

  const handleSaveRename = async (voiceId: string) => {
    if (!editName.trim()) return;
    try {
      const updated = await api.updateVoice(voiceId, { voice_name: editName.trim() });
      setVoices(voices.map((v) => (v.id === voiceId ? updated : v)));
      setEditingId(null);
    } catch (err: any) {
      alert(err.message || 'Failed to rename voice');
    }
  };

  const handleDelete = async (voiceId: string, name: string) => {
    if (!window.confirm(`Are you sure you want to delete voice profile "${name}"? This action cannot be undone.`)) {
      return;
    }
    try {
      await api.deleteVoice(voiceId);
      setVoices(voices.filter((v) => v.id !== voiceId));
      if (previewingId === voiceId) {
        setPreviewAudioUrl(null);
      }
    } catch (err: any) {
      alert(err.message || 'Failed to delete voice profile');
    }
  };

  const handlePlayPreview = async (voice: VoiceProfile) => {
    try {
      setPreviewingId(voice.id);
      setPreviewVoiceName(voice.voice_name);
      setError(null);
      const res = await api.previewVoice(voice.id);
      setPreviewAudioUrl(res.preview_url);
      setPreviewMeta(isAdmin ? `${res.provider} voice ${res.provider_voice_id} · model ${res.model_id}` : 'Generated with your cloned voice');
    } catch (err: any) {
      setError(err.message || 'Failed to generate preview audio from provider');
    } finally {
      setPreviewingId(null);
    }
  };

  const handleSyncToElevenLabs = async (voice: VoiceProfile) => {
    try {
      setSyncingId(voice.id);
      setError(null);
      setNotification(null);
      const updated = await api.syncVoiceToElevenLabs(voice.id);
      setVoices(voices.map((v) => (v.id === voice.id ? updated : v)));
      setNotification(`"${voice.voice_name}" was cloned from its original recording (${updated.provider} voice ${updated.provider_voice_id}). Click Preview to hear it.`);
    } catch (err: any) {
      setError(err.message || (isAdmin ? 'Voice cloning failed. Check that the voice engine is running (start_voice_engine.bat) or your provider settings.' : 'Voice cloning failed. Please try again or contact the administrator.'));
    } finally {
      setSyncingId(null);
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
            <Mic2 className="w-6 h-6 text-brand-400" />
            My Voice Library
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Manage your persistent AI voice clones. Each profile is reusable across Telugu, English, Hindi, and more.
          </p>
        </div>

        <button
          onClick={() => onNavigate('create-voice')}
          className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-lg shadow-brand-600/30 transition transform hover:-translate-y-0.5"
        >
          <Plus className="w-4 h-4" />
          Create New Voice
        </button>
      </div>

      {notification && (
        <div className="p-4 rounded-xl bg-emerald-950/50 border border-emerald-800 text-emerald-200 text-xs flex items-center justify-between">
          <span>{notification}</span>
          <button onClick={() => setNotification(null)} className="text-emerald-400 hover:text-emerald-200">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-red-400 shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => onNavigate('settings')} className="underline font-bold text-red-300 ml-4 shrink-0">
            Open Settings
          </button>
        </div>
      )}

      {/* Voice Match Check (measured accuracy + A/B listening) */}
      {checkVoiceId && voices.find((v) => v.id === checkVoiceId && isUsableVoice(v)) && (
        <VoiceAccuracyPanel
          key={checkVoiceId}
          voice={voices.find((v) => v.id === checkVoiceId)!}
          autoRun={autoRunCheck}
          onClose={() => setCheckVoiceId(null)}
          onUpdated={(reports) =>
            setVoices((vs) => vs.map((v) => (v.id === checkVoiceId ? { ...v, accuracy_report: reports } : v)))
          }
        />
      )}

      {/* Floating Audio Preview Player */}
      {previewAudioUrl && (
        <div className="bg-slate-900/90 border border-brand-500/30 rounded-2xl p-4 shadow-2xl relative animate-fadeIn">
          <button
            onClick={() => setPreviewAudioUrl(null)}
            className="absolute top-3 right-3 text-slate-400 hover:text-slate-200 transition"
          >
            <X className="w-4 h-4" />
          </button>
          <div className="flex items-center gap-2 text-xs font-bold text-brand-400 mb-2">
            <Sparkles className="w-4 h-4" />
            Playing Preview: {previewVoiceName}
          </div>
          {previewMeta && (
            <div className="text-[10px] font-mono text-slate-500 mb-2">Generated now from {previewMeta}</div>
          )}
          <AudioPlayer src={previewAudioUrl} autoPlay={true} />
        </div>
      )}

      {/* Voice Cards Grid */}
      {loading ? (
        <div className="py-20 text-center text-slate-400 text-xs animate-pulse">
          Loading voice profiles...
        </div>
      ) : voices.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-slate-800 p-12 text-center bg-slate-900/40">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-brand-500/10 flex items-center justify-center text-brand-400 mb-4">
            <Mic2 className="w-7 h-7" />
          </div>
          <h3 className="text-base font-bold text-slate-100">No voice profiles enrolled yet</h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto mt-1 mb-6">
            Enroll your voice via file upload, in-browser microphone recording, or submit short samples to check capabilities.
          </p>
          <button
            onClick={() => onNavigate('create-voice')}
            className="px-6 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-lg shadow-brand-600/30 transition"
          >
            Start Voice Enrollment
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {voices.map((voice) => {
            const isEditing = editingId === voice.id;
            const usable = isUsableVoice(voice);
            const isProviderMissing = voice.is_genuine_clone && voice.status === 'provider_missing';
            const failedSelfTest = voice.status === 'failed_self_test';
            const needsReclone = !usable;

            return (
              <div
                key={voice.id}
                className="bg-slate-900/80 border border-slate-800/80 hover:border-slate-700/90 rounded-2xl p-5 shadow-lg flex flex-col justify-between transition-all"
              >
                <div>
                  {/* Card Header */}
                  <div className="flex items-start justify-between gap-3 mb-3">
                    <div className="flex items-center gap-3">
                      <img
                        src={voice.avatar_url || `https://api.dicebear.com/7.x/bottts/svg?seed=${voice.voice_name}`}
                        alt={voice.voice_name}
                        className="w-12 h-12 rounded-2xl bg-slate-800 border border-slate-700 p-0.5 object-cover"
                      />
                      <div>
                        {isEditing ? (
                          <div className="flex items-center gap-1.5">
                            <input
                              type="text"
                              value={editName}
                              onChange={(e) => setEditName(e.target.value)}
                              className="px-2 py-1 text-xs bg-slate-950 border border-brand-500 rounded text-slate-100 font-semibold focus:outline-none"
                              autoFocus
                            />
                            <button
                              onClick={() => handleSaveRename(voice.id)}
                              className="p-1 rounded bg-brand-600 text-white hover:bg-brand-500"
                            >
                              <Check className="w-3.5 h-3.5" />
                            </button>
                            <button
                              onClick={() => setEditingId(null)}
                              className="p-1 rounded bg-slate-800 text-slate-400 hover:text-slate-200"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <div className="flex items-center gap-2">
                            <h3 className="text-sm font-bold text-slate-100 truncate max-w-[150px]">
                              {voice.voice_name}
                            </h3>
                            <button
                              onClick={() => handleStartRename(voice)}
                              className="text-slate-400 hover:text-slate-200 transition"
                              title="Rename Voice"
                            >
                              <Edit2 className="w-3 h-3" />
                            </button>
                          </div>
                        )}

                        {/* Provider status badge */}
                        <div className="flex items-center gap-2 mt-1">
                          {usable ? (
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-brand-500/10 text-brand-400 border border-brand-500/30 font-bold uppercase flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-brand-400" />
                              REAL CLONE{isAdmin ? ` (${voice.provider.toUpperCase()})` : ''}
                            </span>
                          ) : failedSelfTest ? (
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-red-500/10 text-red-400 border border-red-500/30 font-bold uppercase flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
                              FAILED QUALITY TEST
                            </span>
                          ) : isProviderMissing ? (
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-red-500/10 text-red-400 border border-red-500/30 font-bold uppercase flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
                              VOICE UNAVAILABLE
                            </span>
                          ) : voice.is_test_voice ? (
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/30 font-bold uppercase flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
                              TEST VOICE (NOT A CLONE)
                            </span>
                          ) : (
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/30 font-bold uppercase flex items-center gap-1">
                              <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
                              NOT CLONED
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <button
                      onClick={() => handleDelete(voice.id, voice.voice_name)}
                      className="p-1.5 rounded-lg text-slate-500 hover:text-red-400 hover:bg-slate-800/80 transition"
                      title="Delete Voice Profile"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>

                  {/* Non-genuine profiles: explain and offer a real clone from the stored recording */}
                  {needsReclone && (
                    <div className="mb-3 p-3 rounded-xl bg-amber-950/30 border border-amber-800/40 text-[11px] text-amber-300 flex items-center justify-between gap-2">
                      <span>
                        {failedSelfTest
                          ? 'This voice failed the automatic quality self-test: speech generated from it is not intelligible, so it is not offered as an actor. Its recording is probably not clear single-speaker speech (e.g. a movie clip with music). Create a new voice from 30 s – 2 min of clear speech.'
                          : isProviderMissing
                          ? 'This cloned voice is no longer available. Clone it again from your recording.'
                          : voice.is_test_voice
                          ? 'Test profile with synthetic tones; it was never cloned.'
                          : 'Created by the old engine, which played a stock voice instead of yours.'}
                        {voice.has_source_audio ? ' Your original recording is stored.' : ' Original recording is missing; please create a new voice.'}
                      </span>
                      {voice.has_source_audio && (
                        <button
                          onClick={() => handleSyncToElevenLabs(voice)}
                          disabled={syncingId === voice.id}
                          className="px-2.5 py-1 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black font-bold text-[10px] shrink-0 transition flex items-center gap-1"
                        >
                          <Sparkles className={`w-3 h-3 ${syncingId === voice.id ? 'animate-spin' : ''}`} />
                          {syncingId === voice.id ? 'Cloning...' : 'Clone My Voice'}
                        </button>
                      )}
                    </div>
                  )}

                  {/* Languages supported */}
                  <div className="mb-4 bg-slate-950/60 rounded-xl p-3 border border-slate-800/80">
                    <div className="text-[11px] font-semibold text-slate-300 flex items-center gap-1.5 mb-2">
                      <Globe className="w-3.5 h-3.5 text-brand-400" />
                      Multilingual Voice Capabilities
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-300 border border-emerald-500/20 font-medium">
                        Telugu (తెలుగు)
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-blue-500/10 text-blue-300 border border-blue-500/20 font-medium">
                        English
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/20 font-medium">
                        Hindi (हिन्दी)
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-400 font-medium">
                        +13 More
                      </span>
                    </div>
                  </div>
                </div>

                {/* Actions */}
                <div className="pt-2 border-t border-slate-800/80 flex items-center justify-between gap-2">
                  <button
                    onClick={() => handlePlayPreview(voice)}
                    disabled={previewingId === voice.id || !usable}
                    title={usable ? 'Generate a fresh sample with this cloned voice' : 'Clone this voice first'}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    <Play className={`w-3.5 h-3.5 text-brand-400 ${previewingId === voice.id ? 'animate-spin' : ''}`} />
                    {previewingId === voice.id ? 'Generating...' : 'Preview'}
                  </button>
                  <button
                    onClick={() => { setAutoRunCheck(false); setCheckVoiceId(voice.id); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
                    disabled={!usable}
                    title="Measure how closely this clone matches your original recording"
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    <Activity className="w-3.5 h-3.5 text-emerald-400" />
                    {voice.accuracy_report?.en
                      ? `Match: ${voice.accuracy_report.en.checks.speaker_similarity.value.toFixed(2)}`
                      : 'Voice Match Check'}
                  </button>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => onNavigate('tts', { voiceId: voice.id })}
                      className="flex items-center gap-1 px-3 py-1.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-md shadow-brand-600/20 transition"
                      title="Generate TTS with this voice"
                    >
                      <Volume2 className="w-3.5 h-3.5" />
                      TTS
                    </button>
                    <button
                      onClick={() => onNavigate('video', { voiceId: voice.id })}
                      className="flex items-center gap-1 px-3 py-1.5 rounded-xl bg-fuchsia-600 hover:bg-fuchsia-500 text-white text-xs font-bold shadow-md shadow-fuchsia-600/20 transition"
                      title="Dub Video with this voice"
                    >
                      <Video className="w-3.5 h-3.5" />
                      Dub
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
