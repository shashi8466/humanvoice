import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { VoiceProfile, Language, AudioGeneration, isUsableVoice } from '../types';
import { useAuth } from '../contexts/AuthContext';
import {
  Volume2,
  Sparkles,
  Sliders,
  Play,
  RotateCcw,
  Download,
  AlertCircle,
  Coins,
  Globe,
  Mic2,
} from 'lucide-react';
import { AudioPlayer } from '../components/AudioPlayer';

interface TextToSpeechProps {
  onNavigate: (tab: string, meta?: any) => void;
  initialVoiceId?: string;
}

export const TextToSpeech: React.FC<TextToSpeechProps> = ({ onNavigate, initialVoiceId }) => {
  const { refreshUser } = useAuth();

  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [languages, setLanguages] = useState<Language[]>([]);
  const [selectedVoiceId, setSelectedVoiceId] = useState<string>('');
  const [selectedLanguage, setSelectedLanguage] = useState<string>('te'); // default Telugu
  const [inputText, setInputText] = useState<string>(
    'నమస్కారం! ఇది నా క్లోన్ చేయబడిన స్వరం. నేను తెలుగు, ఇంగ్లీష్ మరియు హిందీలలో స్పష్టంగా మాట్లాడగలను.'
  );
  const [title, setTitle] = useState<string>('Multilingual Voiceover');

  // Sliders
  const [stability, setStability] = useState<number>(0.5);
  const [similarity, setSimilarity] = useState<number>(0.85); // higher = closer to the enrolled speaker
  const [style, setStyle] = useState<number>(0.15);
  const [speed, setSpeed] = useState<number>(1.0);

  // Status & Generation output
  const [generating, setGenerating] = useState(false);
  const [generatedAudio, setGeneratedAudio] = useState<AudioGeneration | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [allVoices, lList] = await Promise.all([api.listVoices(), api.getLanguages()]);
      // Only genuine, ready clones can generate speech - never a test/legacy profile.
      const vList = allVoices.filter(isUsableVoice);
      setVoices(vList);
      setLanguages(lList);

      if (initialVoiceId && vList.some((v) => v.id === initialVoiceId)) {
        setSelectedVoiceId(initialVoiceId);
      } else if (vList.length > 0) {
        setSelectedVoiceId(vList[0].id);
      }
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to load voices');
    }
  };

  const handleLanguageChange = (langCode: string) => {
    setSelectedLanguage(langCode);
    if (langCode === 'te') {
      setInputText('నమస్కారం! ఇది నా క్లోన్ చేయబడిన స్వరం. నేను తెలుగులో సహజంగా మాట్లాడగలను.');
    } else if (langCode === 'hi') {
      setInputText('नमस्ते! यह मेरी क्लोन की गई आवाज़ है। मैं हिंदी में सहजता से बोल सकता हूँ।');
    } else if (langCode === 'en') {
      setInputText('Hello! This is my cloned voice. I can speak naturally in English, Telugu, and Hindi.');
    }
  };

  const estimatedCredits = Math.max(5, Math.ceil(inputText.trim().length / 10));

  const handleGenerate = async () => {
    if (!selectedVoiceId) {
      setErrorMessage('Please select a saved voice profile.');
      return;
    }
    if (!inputText.trim()) {
      setErrorMessage('Please enter text to synthesize.');
      return;
    }

    try {
      setGenerating(true);
      setErrorMessage(null);

      const result = await api.generateTTS({
        voice_profile_id: selectedVoiceId,
        input_text: inputText.trim(),
        language: selectedLanguage,
        title: title.trim() || undefined,
        settings: {
          stability,
          similarity_boost: similarity,
          style,
          speed,
        },
      });

      setGeneratedAudio(result);
      await refreshUser();
    } catch (err: any) {
      setErrorMessage(err.message || 'Generation failed on provider');
    } finally {
      setGenerating(false);
    }
  };

  const selectedVoice = voices.find((v) => v.id === selectedVoiceId);

  return (
    <div className="space-y-8 animate-fadeIn max-w-5xl mx-auto">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
          <Volume2 className="w-6 h-6 text-brand-400" />
          AI Text-to-Speech Studio
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Synthesize lifelike speech from text across multiple languages using your single saved voice profile.
        </p>
      </div>

      {errorMessage && (
        <div className="p-4 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs flex items-center gap-3">
          <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      )}

      {voices.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-3xl p-10 text-center">
          <Mic2 className="w-12 h-12 mx-auto text-brand-400 mb-3" />
          <h3 className="text-base font-bold text-slate-100">No Cloned Voices Available</h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto mt-1 mb-6">
            Create a voice clone first. Profiles marked "Not cloned" or "Test voice" in My Voice Library must be
            re-cloned (Clone My Voice) before they can generate speech.
          </p>
          <button
            onClick={() => onNavigate('create-voice')}
            className="px-6 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-lg shadow-brand-600/30 transition"
          >
            Create Voice Profile Now
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Main Left: Text Editor & Language Controls */}
          <div className="lg:col-span-2 space-y-6">
            {/* Voice & Language Selection Bar */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {/* Voice Profile Selector */}
                <div>
                  <label className="block text-xs font-bold text-slate-300 mb-1.5 flex items-center gap-1.5">
                    <Mic2 className="w-3.5 h-3.5 text-brand-400" />
                    Select Voice Profile
                  </label>
                  <select
                    value={selectedVoiceId}
                    onChange={(e) => setSelectedVoiceId(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-slate-100 font-semibold focus:outline-none focus:border-brand-500 transition"
                  >
                    {voices.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.voice_name} ({v.provider.toUpperCase()})
                      </option>
                    ))}
                  </select>
                </div>

                {/* Target Language Selector */}
                <div>
                  <label className="block text-xs font-bold text-slate-300 mb-1.5 flex items-center gap-1.5">
                    <Globe className="w-3.5 h-3.5 text-brand-400" />
                    Target Output Language
                  </label>
                  <select
                    value={selectedLanguage}
                    onChange={(e) => handleLanguageChange(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-slate-100 font-semibold focus:outline-none focus:border-brand-500 transition"
                  >
                    {languages.map((l) => (
                      <option key={l.code} value={l.code}>
                        {l.flag} {l.name} ({l.native})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Title input */}
              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">
                  Title or Script Tag
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. YouTube Intro Narration"
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2 text-xs text-slate-200 focus:outline-none focus:border-brand-500 transition"
                />
              </div>
            </div>

            {/* Large Text Editor */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg space-y-3">
              <div className="flex items-center justify-between">
                <label className="text-xs font-bold text-slate-200 flex items-center gap-2">
                  <Sparkles className="w-3.5 h-3.5 text-brand-400" />
                  Script Editor
                </label>
                <div className="text-[11px] text-slate-400 font-mono">
                  {inputText.length} chars • ~{estimatedCredits} Credits
                </div>
              </div>

              <textarea
                rows={8}
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="Type or paste your text here in Telugu, English, Hindi, or any supported language..."
                className="w-full bg-slate-950 border border-slate-800 rounded-xl p-4 text-xs text-slate-100 focus:outline-none focus:border-brand-500 transition leading-relaxed resize-y font-sans"
              />

              {/* Quick Language Pills */}
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <span className="text-[11px] text-slate-500">Quick Switch:</span>
                <button
                  type="button"
                  onClick={() => handleLanguageChange('te')}
                  className={`text-[11px] px-2.5 py-1 rounded-lg border font-medium transition ${
                    selectedLanguage === 'te'
                      ? 'bg-brand-600 text-white border-brand-500'
                      : 'bg-slate-950 text-slate-400 border-slate-800 hover:border-slate-700'
                  }`}
                >
                  🇮🇳 Telugu (తెలుగు)
                </button>
                <button
                  type="button"
                  onClick={() => handleLanguageChange('en')}
                  className={`text-[11px] px-2.5 py-1 rounded-lg border font-medium transition ${
                    selectedLanguage === 'en'
                      ? 'bg-brand-600 text-white border-brand-500'
                      : 'bg-slate-950 text-slate-400 border-slate-800 hover:border-slate-700'
                  }`}
                >
                  🇺🇸 English
                </button>
                <button
                  type="button"
                  onClick={() => handleLanguageChange('hi')}
                  className={`text-[11px] px-2.5 py-1 rounded-lg border font-medium transition ${
                    selectedLanguage === 'hi'
                      ? 'bg-brand-600 text-white border-brand-500'
                      : 'bg-slate-950 text-slate-400 border-slate-800 hover:border-slate-700'
                  }`}
                >
                  🇮🇳 Hindi (हिन्दी)
                </button>
              </div>
            </div>

            {/* Generate Action Button */}
            <div className="flex items-center justify-between">
              <div className="text-xs text-slate-400 flex items-center gap-1.5">
                <Coins className="w-4 h-4 text-amber-400" />
                <span>Estimated Cost: <strong className="text-amber-400">{estimatedCredits} credits</strong></span>
              </div>

              <button
                onClick={handleGenerate}
                disabled={generating || !inputText.trim() || !selectedVoiceId}
                className={`flex items-center gap-2 px-8 py-3 rounded-xl text-xs font-bold transition shadow-lg ${
                  !generating && inputText.trim() && selectedVoiceId
                    ? 'bg-brand-600 hover:bg-brand-500 text-white shadow-brand-600/30 cursor-pointer transform hover:-translate-y-0.5'
                    : 'bg-slate-800 text-slate-500 cursor-not-allowed shadow-none'
                }`}
              >
                {generating ? (
                  <>
                    <span className="animate-spin w-4 h-4 border-2 border-white border-t-transparent rounded-full" />
                    Synthesizing Speech...
                  </>
                ) : (
                  <>
                    <Volume2 className="w-4 h-4" />
                    Generate Voiceover
                  </>
                )}
              </button>
            </div>

            {/* Generated Audio Result */}
            {generatedAudio && (
              <div className="p-6 rounded-2xl bg-slate-900 border border-brand-500/40 shadow-2xl space-y-4 animate-fadeIn">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-bold text-brand-400">
                    <Sparkles className="w-4 h-4" />
                    Speech Generated Successfully
                  </div>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-brand-500/10 text-brand-400 font-mono font-bold uppercase">
                    {generatedAudio.language} • {generatedAudio.duration.toFixed(1)}s
                    {generatedAudio.model_id ? ` • ${generatedAudio.model_id}` : ''}
                  </span>
                </div>

                <AudioPlayer
                  src={generatedAudio.audio_url}
                  title={generatedAudio.title}
                  subtitle={`${generatedAudio.voice_name} • ${generatedAudio.language.toUpperCase()}`}
                  duration={generatedAudio.duration}
                  autoPlay={true}
                />
              </div>
            )}
          </div>

          {/* Right Sidebar: Voice Tuning Controls */}
          <div className="space-y-6">
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg space-y-5">
              <div className="flex items-center gap-2 text-xs font-bold text-slate-200 border-b border-slate-800 pb-3">
                <Sliders className="w-4 h-4 text-brand-400" />
                Acoustic Voice Tuning
              </div>

              {/* Stability Slider */}
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-300 font-semibold">Stability</span>
                  <span className="font-mono text-brand-400 font-bold">{Math.round(stability * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0.0}
                  max={1.0}
                  step={0.05}
                  value={stability}
                  onChange={(e) => setStability(parseFloat(e.target.value))}
                  className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-brand-500"
                />
                <p className="text-[10px] text-slate-400">
                  Higher = more consistent tone; Lower = more dynamic variance.
                </p>
              </div>

              {/* Similarity Boost Slider */}
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-300 font-semibold">Clarity + Similarity</span>
                  <span className="font-mono text-brand-400 font-bold">{Math.round(similarity * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0.0}
                  max={1.0}
                  step={0.05}
                  value={similarity}
                  onChange={(e) => setSimilarity(parseFloat(e.target.value))}
                  className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-brand-500"
                />
                <p className="text-[10px] text-slate-400">
                  Enhances closeness to the original enrolled speaker profile.
                </p>
              </div>

              {/* Speaking Style Exaggeration Slider */}
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-300 font-semibold">Style / Emotion</span>
                  <span className="font-mono text-brand-400 font-bold">{Math.round(style * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0.0}
                  max={1.0}
                  step={0.05}
                  value={style}
                  onChange={(e) => setStyle(parseFloat(e.target.value))}
                  className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-brand-500"
                />
                <p className="text-[10px] text-slate-400">
                  Amplifies emotional inflections in multilingual delivery.
                </p>
              </div>

              {/* Speed Slider */}
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-300 font-semibold">Speed Pace</span>
                  <span className="font-mono text-brand-400 font-bold">{speed.toFixed(2)}x</span>
                </div>
                <input
                  type="range"
                  min={0.5}
                  max={1.5}
                  step={0.05}
                  value={speed}
                  onChange={(e) => setSpeed(parseFloat(e.target.value))}
                  className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-brand-500"
                />
                <div className="flex justify-between text-[9px] text-slate-400">
                  <span>0.5x Slow</span>
                  <span>1.0x Normal</span>
                  <span>1.5x Fast</span>
                </div>
              </div>

              {/* Reset to defaults */}
              <button
                type="button"
                onClick={() => {
                  setStability(0.5);
                  setSimilarity(0.75);
                  setStyle(0.15);
                  setSpeed(1.0);
                }}
                className="w-full py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold flex items-center justify-center gap-1.5 transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Reset Tuning Defaults
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

