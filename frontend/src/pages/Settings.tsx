import React, { useState, useEffect } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../services/api';
import { SettingsConfig } from '../types';
import {
  Settings as SettingsIcon,
  Key,
  Database,
  Shield,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  User,
  Sparkles,
  Zap,
} from 'lucide-react';

export const Settings: React.FC = () => {
  const { user } = useAuth();
  const [config, setConfig] = useState<SettingsConfig | null>(null);
  const [loading, setLoading] = useState(true);

  // Form states
  const [provider, setProvider] = useState('omnivoice');
  const [apiKey, setApiKey] = useState('');
  const [modelId, setModelId] = useState('eleven_v4');

  // Supabase states
  const [supabaseUrl, setSupabaseUrl] = useState('https://YOUR-PROJECT-REF.supabase.co');
  const [supabaseAnonKey, setSupabaseAnonKey] = useState('');
  const [databaseUrl, setDatabaseUrl] = useState('');
  const [testingSupabase, setTestingSupabase] = useState(false);
  const [testingDb, setTestingDb] = useState(false);

  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState<{
    type: 'success' | 'error' | 'warning';
    message: string;
  } | null>(null);

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      setLoading(true);
      const data = await api.getSettings();
      setConfig(data);
      setProvider(data.provider || 'omnivoice');
      setModelId(data.elevenlabs_model_id || 'eleven_v4');
      if (data.supabase_url) setSupabaseUrl(data.supabase_url);
    } catch (err: any) {
      console.error('Failed to load settings:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleTestKeyOnly = async () => {
    if (!apiKey.trim()) {
      setFeedback({ type: 'warning', message: 'Please enter an ElevenLabs API key to test.' });
      return;
    }
    try {
      setTesting(true);
      setFeedback(null);
      const res = await api.testApiKey(apiKey.trim());
      if (res.valid) {
        setFeedback({
          type: 'success',
          message: `Key verified with ElevenLabs! Tier: ${res.tier?.toUpperCase()} • Characters: ${res.character_count?.toLocaleString()} / ${res.character_limit?.toLocaleString()}`,
        });
      } else {
        setFeedback({
          type: 'error',
          message: res.error || 'ElevenLabs rejected this API Key. Please verify in ElevenLabs dashboard.',
        });
      }
    } catch (err: any) {
      setFeedback({ type: 'error', message: err.message || 'Verification request failed.' });
    } finally {
      setTesting(false);
    }
  };

  const handleTestSupabase = async () => {
    if (!supabaseAnonKey.trim()) {
      setFeedback({ type: 'warning', message: 'Please enter a Supabase Anon or Service Role Key to test.' });
      return;
    }
    try {
      setTestingSupabase(true);
      setFeedback(null);
      const res = await api.testSupabaseKey(supabaseAnonKey.trim(), supabaseUrl.trim());
      if (res.valid) {
        setFeedback({ type: 'success', message: res.message || 'Supabase API connection successful!' });
      } else {
        setFeedback({ type: 'error', message: res.error || 'Failed to authenticate with Supabase API.' });
      }
    } catch (err: any) {
      setFeedback({ type: 'error', message: err.message || 'Supabase connection test failed.' });
    } finally {
      setTestingSupabase(false);
    }
  };

  const handleTestDb = async () => {
    if (!databaseUrl.trim()) {
      setFeedback({ type: 'warning', message: 'Please enter a Database URL to test.' });
      return;
    }
    try {
      setTestingDb(true);
      setFeedback(null);
      const res = await api.testDatabaseUrl(databaseUrl.trim());
      if (res.valid) {
        setFeedback({ type: 'success', message: res.message || 'PostgreSQL database connection successful!' });
      } else {
        setFeedback({ type: 'error', message: res.error || 'Failed to connect to database.' });
      }
    } catch (err: any) {
      setFeedback({ type: 'error', message: err.message || 'Database test failed.' });
    } finally {
      setTestingDb(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSaving(true);
      setFeedback(null);

      await api.updateSettings({
        provider,
        elevenlabs_api_key: apiKey.trim() ? apiKey.trim() : undefined,
        elevenlabs_model_id: modelId,
        supabase_url: supabaseUrl.trim() || undefined,
        supabase_anon_key: supabaseAnonKey.trim() || undefined,
        database_url: databaseUrl.trim() || undefined,
      });

      setApiKey('');
      setSupabaseAnonKey('');
      await loadSettings();
      setFeedback({
        type: 'success',
        message: 'Settings saved and activated successfully!',
      });
    } catch (err: any) {
      setFeedback({
        type: 'error',
        message: err.message || 'Failed to save settings.',
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-8 animate-fadeIn max-w-3xl mx-auto">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
          <SettingsIcon className="w-6 h-6 text-brand-400" />
          Application Settings & AI Provider
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Configure production credentials for authentic speaker voice cloning and multilingual speech synthesis.
        </p>
      </div>

      {feedback && (
        <div
          className={`p-4 rounded-xl border text-xs flex items-center gap-3 ${
            feedback.type === 'success'
              ? 'bg-emerald-950/50 border-emerald-800 text-emerald-200'
              : feedback.type === 'warning'
              ? 'bg-amber-950/50 border-amber-800 text-amber-200'
              : 'bg-red-950/50 border-red-800 text-red-200'
          }`}
        >
          {feedback.type === 'success' ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          ) : feedback.type === 'warning' ? (
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
          )}
          <span>{feedback.message}</span>
        </div>
      )}

      {/* Provider Connection Status Banner */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-brand-500/10 text-brand-400">
              <Zap className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-100">AI Engine Status</h3>
              <p className="text-xs text-slate-400">ElevenLabs Instant Voice Cloning & Multilingual TTS</p>
            </div>
          </div>

          <div>
            {config?.connection_status === 'connected' ? (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-bold">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                ELEVENLABS CONNECTED
              </span>
            ) : config?.connection_status === 'invalid_key' ? (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-red-500/10 border border-red-500/30 text-red-400 text-xs font-bold">
                <span className="w-2 h-2 rounded-full bg-red-400" />
                INVALID API KEY
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-400 text-xs font-bold">
                <span className="w-2 h-2 rounded-full bg-amber-400" />
                API KEY NOT CONFIGURED
              </span>
            )}
          </div>
        </div>

        {/* Detailed Status Breakdown */}
        {config?.connection_status === 'connected' && config.user_info ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs pt-1">
            <div className="bg-slate-950/60 p-3 rounded-xl border border-slate-800">
              <span className="text-slate-400 block text-[11px]">Subscription Tier</span>
              <span className="font-bold text-white uppercase tracking-wide">
                {config.user_info.tier}
              </span>
            </div>
            <div className="bg-slate-950/60 p-3 rounded-xl border border-slate-800">
              <span className="text-slate-400 block text-[11px]">Characters Used</span>
              <span className="font-bold text-white">
                {config.user_info.character_count.toLocaleString()} / {config.user_info.character_limit.toLocaleString()}
              </span>
            </div>
            <div className="bg-slate-950/60 p-3 rounded-xl border border-slate-800">
              <span className="text-slate-400 block text-[11px]">Instant Voice Cloning</span>
              <span className="font-bold text-emerald-400">Supported</span>
            </div>
          </div>
        ) : (
          <div className="p-4 rounded-xl bg-amber-950/20 border border-amber-800/40 text-xs text-amber-300 space-y-1">
            <strong>Action Required for Genuine Voice Cloning:</strong>
            <p className="text-slate-400 leading-relaxed">
              Without an active ElevenLabs API key, real speaker identity cloning is unavailable. Please obtain an API key from{' '}
              <a
                href="https://elevenlabs.io"
                target="_blank"
                rel="noreferrer"
                className="text-amber-400 underline font-semibold"
              >
                elevenlabs.io
              </a>{' '}
              and paste it below.
            </p>
          </div>
        )}
      </div>

      {/* Provider Credentials Form */}
      <form onSubmit={handleSave} className="bg-slate-900/80 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-5">
        <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
          <Key className="w-4 h-4 text-amber-400" />
          ElevenLabs API Credentials
        </h3>

        <div className="space-y-2">
          <label className="block text-xs font-semibold text-slate-300">
            Active Provider Mode
          </label>
          <select
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-slate-100 font-semibold focus:outline-none focus:border-brand-500"
          >
            <option value="omnivoice">OmniVoice — free, local voice cloning (no subscription)</option>
            <option value="elevenlabs">ElevenLabs Instant Voice Cloning (Starter plan or higher)</option>
          </select>
          <p className="text-[11px] text-slate-400">
            {provider === 'omnivoice'
              ? 'Your voice is cloned on this computer by the open-source OmniVoice model (k2-fsa). It supports Telugu, English, Hindi and 600+ languages. The voice engine must be running (start_voice_engine.bat). Model licence is non-commercial (CC-BY-NC).'
              : 'Your recording is cloned by ElevenLabs. Speech uses the eleven_v4 model, which keeps your voice across Telugu, English, Hindi and more. The API key needs "Voices: Write" and "Text to Speech" permissions.'}
          </p>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label className="block text-xs font-semibold text-slate-300">
              ElevenLabs API Key
            </label>
            {config?.elevenlabs_api_key_configured && (
              <span className="text-[11px] text-slate-400 font-mono">
                Current Key: {config.elevenlabs_api_key_masked}
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <input
              type="password"
              placeholder={config?.elevenlabs_api_key_configured ? 'Leave blank to keep existing key, or enter new key' : 'xi-...'}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-brand-500 font-mono"
            />
            <button
              type="button"
              onClick={handleTestKeyOnly}
              disabled={testing || !apiKey.trim()}
              className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition disabled:opacity-50"
            >
              {testing ? 'Testing...' : 'Test Key'}
            </button>
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-xs font-semibold text-slate-300">
            Model Engine Identifier
          </label>
          <select
            value={modelId}
            onChange={(e) => setModelId(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-slate-100 font-semibold focus:outline-none focus:border-brand-500"
          >
            <option value="eleven_v4">eleven_v4 (Recommended: Telugu, English, Hindi + 90 languages)</option>
            <option value="eleven_v3">eleven_v3 (Telugu, English, Hindi + 70 languages)</option>
            <option value="eleven_multilingual_v2">eleven_multilingual_v2 (no Telugu; Telugu requests use eleven_v4)</option>
            <option value="eleven_flash_v2_5">eleven_flash_v2_5 (low latency; no Telugu; Telugu requests use eleven_v4)</option>
          </select>
          <p className="text-[11px] text-slate-400">
            The model only affects synthesis. Your cloned voice ID stays the same for every language.
          </p>
        </div>

        <div className="pt-2 flex items-center justify-end">
          <button
            type="submit"
            disabled={saving}
            className="px-6 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-lg shadow-brand-600/30 transition transform hover:-translate-y-0.5 disabled:opacity-50"
          >
            {saving ? 'Saving...' : 'Save AI Configuration'}
          </button>
        </div>
      </form>

      {/* Supabase & Cloud Database Configuration */}
      <form onSubmit={handleSave} className="bg-slate-900/80 border border-slate-800 rounded-3xl p-6 shadow-xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-400">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-100">Supabase Backend & PostgreSQL</h3>
              <p className="text-xs text-slate-400">Project ID: YOUR-PROJECT-REF</p>
            </div>
          </div>

          <div>
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-bold font-mono">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              {config?.database_type?.toUpperCase() || 'SQLITE'} ACTIVE
            </span>
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-xs font-semibold text-slate-300">
            Supabase Project URL
          </label>
          <input
            type="text"
            value={supabaseUrl}
            onChange={(e) => setSupabaseUrl(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-brand-500 font-mono"
            placeholder="https://YOUR-PROJECT-REF.supabase.co"
          />
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label className="block text-xs font-semibold text-slate-300">
              Supabase Anon / Service Role Key
            </label>
            {config?.supabase_anon_key_configured && (
              <span className="text-[11px] text-slate-400 font-mono">
                Current Key: {config.supabase_anon_key_masked}
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <input
              type="password"
              placeholder={config?.supabase_anon_key_configured ? 'Leave blank to keep existing key, or enter new key' : 'eyJhbGci...'}
              value={supabaseAnonKey}
              onChange={(e) => setSupabaseAnonKey(e.target.value)}
              className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-brand-500 font-mono"
            />
            <button
              type="button"
              onClick={handleTestSupabase}
              disabled={testingSupabase || !supabaseAnonKey.trim()}
              className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition disabled:opacity-50"
            >
              {testingSupabase ? 'Testing...' : 'Test Supabase'}
            </button>
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label className="block text-xs font-semibold text-slate-300">
              PostgreSQL Database URL
            </label>
            {config?.database_url_masked && (
              <span className="text-[11px] text-slate-400 font-mono">
                Active: {config.database_url_masked}
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              placeholder="postgresql://postgres:[PASSWORD]@db.YOUR-PROJECT-REF.supabase.co:5432/postgres"
              value={databaseUrl}
              onChange={(e) => setDatabaseUrl(e.target.value)}
              className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-brand-500 font-mono"
            />
            <button
              type="button"
              onClick={handleTestDb}
              disabled={testingDb || !databaseUrl.trim()}
              className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition disabled:opacity-50"
            >
              {testingDb ? 'Testing...' : 'Test DB'}
            </button>
          </div>
          <p className="text-[11px] text-slate-400">
            Enter your Supabase database password in the connection string to migrate data storage directly to your Supabase PostgreSQL instance.
          </p>
        </div>

        <div className="pt-2 flex items-center justify-end">
          <button
            type="submit"
            disabled={saving}
            className="px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold shadow-lg shadow-emerald-600/30 transition transform hover:-translate-y-0.5 disabled:opacity-50"
          >
            {saving ? 'Saving...' : 'Save Supabase & DB Configuration'}
          </button>
        </div>
      </form>

      {/* Account Info */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
          <User className="w-4 h-4 text-brand-400" />
          Active Account
        </h3>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <span className="text-slate-400 block mb-1">Email Address</span>
            <span className="font-semibold text-slate-100">{user?.email}</span>
          </div>
          <div>
            <span className="text-slate-400 block mb-1">Display Name</span>
            <span className="font-semibold text-slate-100">{user?.full_name || 'Creator'}</span>
          </div>
        </div>
      </div>
    </div>
  );
};
