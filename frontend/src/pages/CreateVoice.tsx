import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { ShortSampleCheck, SettingsConfig } from '../types';
import { AudioRecorder } from '../components/AudioRecorder';
import { AudioPlayer } from '../components/AudioPlayer';
import { ConsentModal } from '../components/ConsentModal';
import {
  Upload,
  Mic,
  Zap,
  FileAudio,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  HelpCircle,
  X,
  Sparkles,
  ArrowRight,
  Key,
} from 'lucide-react';

interface CreateVoiceProps {
  onNavigate: (tab: string, meta?: any) => void;
}

export const CreateVoice: React.FC<CreateVoiceProps> = ({ onNavigate }) => {
  const { isAdmin } = useAuth();
  const [activeMethod, setActiveMethod] = useState<'upload' | 'record' | 'short'>('upload');
  const [voiceName, setVoiceName] = useState('');
  const [voiceDescription, setVoiceDescription] = useState('');
  const [settingsConfig, setSettingsConfig] = useState<SettingsConfig | null>(null);
  // Genuine cloning engine chosen in Settings: free local OmniVoice (default) or paid ElevenLabs.
  // Non-admin users never see or choose the engine: the server uses its configured one ('default').
  const selectedProvider = !isAdmin ? 'default' : settingsConfig?.provider === 'elevenlabs' ? 'elevenlabs' : 'omnivoice';

  // Audio state
  const [stagedAudioPath, setStagedAudioPath] = useState<string | null>(null);
  const [stagedAudioUrl, setStagedAudioUrl] = useState<string | null>(null);
  const [stagedDuration, setStagedDuration] = useState<number>(0);
  const [stagedMetrics, setStagedMetrics] = useState<{
    speech_detected: boolean;
    quality_rating: string;
    noise_level: string;
  } | null>(null);

  // Short sample diagnostic state
  const [shortCheckResult, setShortCheckResult] = useState<ShortSampleCheck | null>(null);
  const [isAnalyzingShort, setIsAnalyzingShort] = useState(false);

  // UI status
  const [uploading, setUploading] = useState(false);
  const [isConsentOpen, setIsConsentOpen] = useState(false);
  const [cloningStatus, setCloningStatus] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (isAdmin) checkProviderSettings();
  }, [isAdmin]);

  const checkProviderSettings = async () => {
    try {
      const cfg = await api.getSettings();
      setSettingsConfig(cfg);
    } catch {
      // ignore
    }
  };

  const resetStagedAudio = () => {
    setStagedAudioPath(null);
    setStagedAudioUrl(null);
    setStagedDuration(0);
    setStagedMetrics(null);
    setShortCheckResult(null);
    setErrorMessage(null);
  };

  // Method A: File Upload
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      setUploading(true);
      setErrorMessage(null);
      const res = await api.uploadVoiceAudio(file);
      setStagedAudioPath(res.file_path);
      setStagedAudioUrl(res.audio_url);
      setStagedDuration(res.duration);
      setStagedMetrics({
        speech_detected: res.speech_detected,
        quality_rating: res.quality_rating,
        noise_level: res.noise_level,
      });
      if (!voiceName) {
        setVoiceName(file.name.replace(/\.[^/.]+$/, '').replace(/[-_]/g, ' '));
      }
    } catch (err: any) {
      setErrorMessage(err.message || 'Audio upload failed');
    } finally {
      setUploading(false);
    }
  };

  // Method B: Direct Microphone Recording
  const handleRecordingComplete = async (blob: Blob, durationSeconds: number) => {
    try {
      setUploading(true);
      setErrorMessage(null);
      const res = await api.recordVoiceAudio(blob);
      setStagedAudioPath(res.file_path);
      setStagedAudioUrl(res.audio_url);
      setStagedDuration(durationSeconds || res.duration);
      setStagedMetrics({
        speech_detected: res.speech_detected,
        quality_rating: res.quality_rating,
        noise_level: res.noise_level,
      });
      if (!voiceName) {
        setVoiceName('My Studio Voice');
      }
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to save recording');
    } finally {
      setUploading(false);
    }
  };

  // Method C: Short Sample Validation
  const handleShortSampleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      setIsAnalyzingShort(true);
      setErrorMessage(null);
      setShortCheckResult(null);

      // 1. Run provider capability diagnostic
      const check = await api.checkShortSample(file, selectedProvider);
      setShortCheckResult(check);

      // 2. Also upload to stage it if acceptable
      if (check.can_proceed) {
        const uploadRes = await api.uploadVoiceAudio(file);
        setStagedAudioPath(uploadRes.file_path);
        setStagedAudioUrl(uploadRes.audio_url);
        setStagedDuration(uploadRes.duration);
        setStagedMetrics({
          speech_detected: uploadRes.speech_detected,
          quality_rating: uploadRes.quality_rating,
          noise_level: uploadRes.noise_level,
        });
      }
      if (!voiceName) {
        setVoiceName(file.name.replace(/\.[^/.]+$/, '').replace(/[-_]/g, ' '));
      }
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to evaluate short audio sample');
    } finally {
      setIsAnalyzingShort(false);
    }
  };

  // Trigger Consent Modal
  const initiateClone = () => {
    if (!voiceName.trim()) {
      setErrorMessage('Please enter a voice profile name.');
      return;
    }
    if (!stagedAudioPath) {
      setErrorMessage('Please provide an audio recording first.');
      return;
    }

    if (isAdmin && selectedProvider === 'elevenlabs' && settingsConfig && !settingsConfig.elevenlabs_api_key_configured) {
      setErrorMessage('ElevenLabs API Key is not configured. Add a key with "Voices: Write" and "Text to Speech" permissions in Settings to clone your voice.');
      return;
    }
    if (stagedMetrics && !stagedMetrics.speech_detected) {
      setErrorMessage('No human speech was detected in this recording, so it cannot be cloned. Please record or upload clear speech.');
      return;
    }

    setIsConsentOpen(true);
  };

  // Final Clone Execution
  const handleConsentConfirmed = async (declarationText: string, verificationPhrase: string) => {
    setIsConsentOpen(false);
    try {
      setCloningStatus(
        !isAdmin
          ? 'Cloning your voice from your recording and verifying it. This can take a minute...'
          : selectedProvider !== 'elevenlabs'
          ? 'Cloning your voice on the local OmniVoice engine (selecting the best reference, transcribing, encoding). This can take a minute on CPU...'
          : 'Uploading your recording to ElevenLabs Instant Voice Cloning and verifying the cloned voice...'
      );
      setErrorMessage(null);

      const profile = await api.cloneVoice({
        voice_name: voiceName.trim(),
        description: voiceDescription.trim() || undefined,
        audio_file_path: stagedAudioPath!,
        provider_name: selectedProvider,
        consent_type: 'owner_declaration',
        declaration_text: declarationText,
        verification_phrase: verificationPhrase,
      });

      setCloningStatus(null);
      onNavigate('voices', { createdVoiceId: profile.id });
    } catch (err: any) {
      setCloningStatus(null);
      setErrorMessage(err.message || 'Voice cloning failed on provider');
    }
  };

  return (
    <div className="space-y-8 animate-fadeIn max-w-5xl mx-auto">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
          <Sparkles className="w-6 h-6 text-brand-400" />
          Create New AI Voice Profile
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Clone your voice once, use forever in Telugu, English, Hindi, and 14+ languages.
        </p>
      </div>

      {/* Engine Selector (admin only) */}
      {isAdmin && (
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5 shadow-xl flex flex-col md:flex-row items-center justify-between gap-4">
        <div>
          <span className="text-sm font-bold text-white flex items-center gap-2">
            <Zap className="w-4 h-4 text-emerald-400" />
            AI Voice Cloning Engine
          </span>
          <p className="text-xs text-slate-400 mt-0.5">
            {selectedProvider === 'omnivoice'
              ? 'OmniVoice (free, runs on this computer): the engine picks the cleanest stretch of your recording and builds a voice clone from it. The same cloned voice is used for Preview, Text-to-Speech and Video in Telugu, English, Hindi and more.'
              : 'ElevenLabs Instant Voice Cloning: your actual recording is sent to ElevenLabs, which builds a clone of your voice. Requires a Starter plan or higher.'}
          </p>
        </div>

        <div className="flex bg-slate-950 p-1.5 rounded-2xl border border-slate-800 w-full md:w-auto shrink-0">
          <span className="flex-1 md:flex-initial px-4 py-2.5 rounded-xl text-xs font-bold flex items-center justify-center gap-2 bg-brand-600 text-white shadow-lg shadow-brand-600/30">
            <Zap className="w-3.5 h-3.5" />
            {selectedProvider === 'omnivoice' ? 'OmniVoice (Free, Local)' : 'ElevenLabs Voice Clone'}
          </span>
        </div>
      </div>
      )}

      {/* ElevenLabs key missing notice (admin only) */}
      {isAdmin && selectedProvider === 'elevenlabs' && settingsConfig && !settingsConfig.elevenlabs_api_key_configured && (
        <div className="p-4 rounded-2xl bg-amber-950/40 border border-amber-800/60 text-xs text-amber-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-lg">
          <div className="flex items-center gap-2.5">
            <Key className="w-5 h-5 text-amber-400 shrink-0" />
            <div>
              <span className="font-bold block text-white">ElevenLabs API Key Required</span>
              <span className="text-slate-300">
                Voice cloning needs an ElevenLabs API key with "Voices: Write" and "Text to Speech" permissions.
              </span>
            </div>
          </div>
          <button
            onClick={() => onNavigate('settings')}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-black font-bold text-xs shrink-0 transition"
          >
            Configure in Settings
          </button>
        </div>
      )}

      {errorMessage && (
        <div className="p-4 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
            <span>{errorMessage}</span>
          </div>
          {errorMessage.includes('Settings') && (
            <button
              onClick={() => onNavigate('settings')}
              className="underline font-bold text-red-300 hover:text-white shrink-0"
            >
              Go to Settings
            </button>
          )}
        </div>
      )}

      {/* Three Enrollment Methods Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Method A */}
        <button
          onClick={() => {
            setActiveMethod('upload');
            resetStagedAudio();
          }}
          className={`text-left p-5 rounded-2xl border transition-all relative ${
            activeMethod === 'upload'
              ? 'bg-slate-900 border-brand-500 shadow-xl shadow-brand-500/10'
              : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
          }`}
        >
          <div className="w-10 h-10 rounded-xl bg-brand-500/10 flex items-center justify-center text-brand-400 mb-3">
            <Upload className="w-5 h-5" />
          </div>
          <div className="text-xs font-bold uppercase tracking-wider text-brand-400 mb-1">Method A</div>
          <h3 className="text-sm font-bold text-slate-100">Upload Voice File</h3>
          <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">
            Upload an existing MP3, WAV, M4A, or FLAC recording with drag & drop preview.
          </p>
        </button>

        {/* Method B */}
        <button
          onClick={() => {
            setActiveMethod('record');
            resetStagedAudio();
          }}
          className={`text-left p-5 rounded-2xl border transition-all relative ${
            activeMethod === 'record'
              ? 'bg-slate-900 border-brand-500 shadow-xl shadow-brand-500/10'
              : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
          }`}
        >
          <div className="w-10 h-10 rounded-xl bg-purple-500/10 flex items-center justify-center text-purple-400 mb-3">
            <Mic className="w-5 h-5" />
          </div>
          <div className="text-xs font-bold uppercase tracking-wider text-purple-400 mb-1">Method B</div>
          <h3 className="text-sm font-bold text-slate-100">Record Live Audio</h3>
          <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">
            In-browser studio with live waveforms, pause, resume, and real-time visualization.
          </p>
        </button>

        {/* Method C */}
        <button
          onClick={() => {
            setActiveMethod('short');
            resetStagedAudio();
          }}
          className={`text-left p-5 rounded-2xl border transition-all relative ${
            activeMethod === 'short'
              ? 'bg-slate-900 border-brand-500 shadow-xl shadow-brand-500/10'
              : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
          }`}
        >
          <div className="w-10 h-10 rounded-xl bg-amber-500/10 flex items-center justify-center text-amber-400 mb-3">
            <Zap className="w-5 h-5" />
          </div>
          <div className="text-xs font-bold uppercase tracking-wider text-amber-400 mb-1">Method C</div>
          <h3 className="text-sm font-bold text-slate-100">Check Short Sample</h3>
          <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">
            Test 1–2 second samples against AI provider minimum capability thresholds.
          </p>
        </button>
      </div>

      {/* Main Studio Body Based on Method */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6">
        {/* Method A: File Upload UI */}
        {activeMethod === 'upload' && (
          <div className="space-y-4">
            <div className="border-2 border-dashed border-slate-700 hover:border-brand-500/80 rounded-2xl p-8 text-center bg-slate-950/40 transition">
              <input
                type="file"
                accept="audio/*"
                onChange={handleFileUpload}
                id="file-upload-input"
                className="hidden"
              />
              <label htmlFor="file-upload-input" className="cursor-pointer block">
                <div className="w-12 h-12 mx-auto rounded-xl bg-brand-500/10 flex items-center justify-center text-brand-400 mb-3">
                  <Upload className="w-6 h-6" />
                </div>
                <h4 className="text-sm font-bold text-slate-200">
                  {uploading ? 'Processing Audio File...' : 'Click or Drag & Drop audio file'}
                </h4>
                <p className="text-xs text-slate-400 mt-1">MP3, WAV, M4A, OGG, or FLAC up to 50MB</p>
                <p className="text-[11px] text-brand-400 mt-2 font-medium">
                  Recommended: 1 to 2 minutes of continuous natural speech for optimal cloning fidelity
                </p>
              </label>
            </div>
          </div>
        )}

        {/* Method B: Live Audio Recording UI */}
        {activeMethod === 'record' && (
          <div className="space-y-4">
            <AudioRecorder
              onRecordingComplete={handleRecordingComplete}
              recommendedDuration="1–2 minutes of clear speech"
            />
          </div>
        )}

        {/* Method C: Short Sample Validation UI */}
        {activeMethod === 'short' && (
          <div className="space-y-6">
            <div className="bg-slate-950/60 border border-slate-800 rounded-2xl p-6">
              <h3 className="text-sm font-bold text-slate-200 mb-1 flex items-center gap-2">
                <Zap className="w-4 h-4 text-amber-400" />
                1–2 Second Short Sample Capability Verification
              </h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                Upload very brief audio snippets to test whether the selected AI provider can construct a reliable acoustic identity. We provide honest capability assessments without fake guarantees.
              </p>

              <div className="mt-4">
                <input
                  type="file"
                  accept="audio/*"
                  onChange={handleShortSampleUpload}
                  id="short-sample-input"
                  className="hidden"
                />
                <label
                  htmlFor="short-sample-input"
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold cursor-pointer border border-slate-700 transition"
                >
                  <FileAudio className="w-4 h-4 text-amber-400" />
                  {isAnalyzingShort ? 'Analyzing Sample...' : 'Select Short Audio Sample'}
                </label>
              </div>
            </div>

            {/* Diagnostic Result Card */}
            {shortCheckResult && (
              <div
                className={`p-6 rounded-2xl border transition-all ${
                  shortCheckResult.can_proceed
                    ? 'bg-emerald-950/30 border-emerald-800/80 text-emerald-200'
                    : 'bg-amber-950/30 border-amber-800/80 text-amber-200'
                }`}
              >
                <div className="flex items-start gap-4">
                  {shortCheckResult.can_proceed ? (
                    <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="w-6 h-6 text-amber-400 shrink-0 mt-0.5" />
                  )}

                  <div className="space-y-2 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="text-sm font-bold text-white">
                        Voice Sample Assessment{isAdmin ? ` (${shortCheckResult.provider_name})` : ''}
                      </h4>
                      <span className="text-[10px] px-2 py-0.5 rounded-full font-bold uppercase tracking-wider bg-black/40 border border-current">
                        Rating: {shortCheckResult.quality_rating}
                      </span>
                    </div>

                    <p className="text-xs leading-relaxed">{shortCheckResult.message}</p>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 text-[11px] font-mono">
                      <div className="bg-black/30 p-2 rounded-lg">
                        <span className="text-slate-400 block">Duration</span>
                        <span className="font-bold text-white">{shortCheckResult.duration_seconds.toFixed(1)}s</span>
                      </div>
                      <div className="bg-black/30 p-2 rounded-lg">
                        <span className="text-slate-400 block">Speech Present</span>
                        <span className="font-bold text-white">{shortCheckResult.speech_detected ? 'Yes' : 'No'}</span>
                      </div>
                      <div className="bg-black/30 p-2 rounded-lg">
                        <span className="text-slate-400 block">Provider Min</span>
                        <span className="font-bold text-white">{shortCheckResult.provider_minimum_seconds}s</span>
                      </div>
                      <div className="bg-black/30 p-2 rounded-lg">
                        <span className="text-slate-400 block">Cloning Feasible</span>
                        <span className="font-bold text-white">{shortCheckResult.can_proceed ? 'Supported' : 'Below Min'}</span>
                      </div>
                    </div>

                    <div className="mt-3 p-3 rounded-xl bg-black/40 border border-current/20 text-xs">
                      <strong className="block mb-1 text-white">Recommendation:</strong>
                      {shortCheckResult.recommendation}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Staged Audio Preview & Details */}
        {stagedAudioUrl && (
          <div className="p-5 rounded-2xl bg-slate-950 border border-slate-800 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-bold text-emerald-400">
                <CheckCircle2 className="w-4 h-4" />
                Audio Recording Ready ({stagedDuration.toFixed(1)} seconds)
              </div>
              <button
                onClick={resetStagedAudio}
                className="text-xs text-slate-400 hover:text-red-400 transition"
              >
                Remove
              </button>
            </div>

            <AudioPlayer src={stagedAudioUrl} title="Staged Voice Sample" duration={stagedDuration} />

            {stagedMetrics && (
              <div className="flex flex-wrap gap-2 text-[11px] font-medium text-slate-300">
                <span className="px-2 py-1 rounded bg-slate-900 border border-slate-800">
                  Speech: <strong className="text-emerald-400">Detected</strong>
                </span>
                <span className="px-2 py-1 rounded bg-slate-900 border border-slate-800">
                  Quality: <strong className="text-emerald-400">{stagedMetrics.quality_rating}</strong>
                </span>
                <span className="px-2 py-1 rounded bg-slate-900 border border-slate-800">
                  Noise: <strong className="text-slate-200">{stagedMetrics.noise_level}</strong>
                </span>
              </div>
            )}
          </div>
        )}

        {/* Voice Profile Metadata Form */}
        <div className="space-y-4 pt-4 border-t border-slate-800">
          <div>
            <label className="block text-xs font-bold text-slate-200 mb-1.5">
              Voice Profile Name <span className="text-red-400">*</span>
            </label>
            <input
              type="text"
              placeholder="e.g. Anand Narrator Voice, Priya Official"
              value={voiceName}
              onChange={(e) => setVoiceName(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-xs text-slate-100 focus:outline-none focus:border-brand-500 transition"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-200 mb-1.5">
              Description or Tags (Optional)
            </label>
            <input
              type="text"
              placeholder="e.g. Formal documentary narrator, Telugu & English scripts"
              value={voiceDescription}
              onChange={(e) => setVoiceDescription(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-xs text-slate-100 focus:outline-none focus:border-brand-500 transition"
            />
          </div>
        </div>

        {/* Submit Action */}
        <div className="pt-2 flex items-center justify-between">
          <div className="text-xs text-slate-400">
            Cost: <span className="font-bold text-amber-400">100 Credits</span> (One-time enrollment)
          </div>

          <button
            onClick={initiateClone}
            disabled={!stagedAudioPath || !voiceName.trim() || !!cloningStatus}
            className={`flex items-center gap-2 px-7 py-3 rounded-xl text-xs font-bold transition shadow-lg ${
              stagedAudioPath && voiceName.trim() && !cloningStatus
                ? 'bg-brand-600 hover:bg-brand-500 text-white shadow-brand-600/30 cursor-pointer transform hover:-translate-y-0.5'
                : 'bg-slate-800 text-slate-500 cursor-not-allowed shadow-none'
            }`}
          >
            {cloningStatus ? (
              <>
                <span className="animate-spin w-4 h-4 border-2 border-white border-t-transparent rounded-full" />
                {cloningStatus}
              </>
            ) : (
              <>
                Confirm Consent & Clone Voice
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </div>
      </div>

      {/* Mandatory Consent Modal */}
      <ConsentModal
        isOpen={isConsentOpen}
        onClose={() => setIsConsentOpen(false)}
        onConfirm={handleConsentConfirmed}
        voiceName={voiceName}
      />
    </div>
  );
};
