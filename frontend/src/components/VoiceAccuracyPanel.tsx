import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { AccuracyReport, CheckStatus, VoiceProfile } from '../types';
import { AudioPlayer } from './AudioPlayer';
import { Activity, CheckCircle2, AlertTriangle, XCircle, ThumbsUp, ThumbsDown, RefreshCw, Info, X } from 'lucide-react';

const LANGS = [
  { code: 'en', label: 'English' },
  { code: 'te', label: 'Telugu' },
  { code: 'hi', label: 'Hindi' },
];

const statusStyle: Record<CheckStatus, string> = {
  good: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30',
  warning: 'bg-amber-500/10 text-amber-300 border-amber-500/30',
  mismatch: 'bg-red-500/10 text-red-300 border-red-500/30',
  unknown: 'bg-slate-800 text-slate-400 border-slate-700',
};
const statusText: Record<CheckStatus, string> = { good: 'Close match', warning: 'Some difference', mismatch: 'Mismatch', unknown: 'Not measurable' };

const StatusChip: React.FC<{ s: CheckStatus }> = ({ s }) => (
  <span className={`text-[10px] font-bold px-2 py-0.5 rounded border uppercase ${statusStyle[s]}`}>{statusText[s]}</span>
);

interface Props {
  voice: VoiceProfile;
  autoRun?: boolean;
  onClose: () => void;
  onUpdated: (reports: Record<string, AccuracyReport>) => void;
}

/**
 * Measured voice-accuracy check. Generates a NEW sentence with the cloned voice and compares it with a
 * held-out part of the user's original recording. Shows both clips for listening + every measurement.
 */
export const VoiceAccuracyPanel: React.FC<Props> = ({ voice, autoRun, onClose, onUpdated }) => {
  const [lang, setLang] = useState('en');
  const [reports, setReports] = useState<Record<string, AccuracyReport>>(voice.accuracy_report || {});
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const report = reports[lang];

  const run = async (language = lang) => {
    try {
      setRunning(true);
      setError(null);
      const r = await api.evaluateVoice(voice.id, language);
      const next = { ...reports, [language]: r };
      setReports(next);
      onUpdated(next);
    } catch (e: any) {
      setError(e.message || 'Voice check failed');
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    if (autoRun && !voice.accuracy_report?.en) run('en');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rate = async (likeMe: boolean) => {
    try {
      const r = await api.recordListeningVerdict(voice.id, lang, likeMe);
      const next = { ...reports, [lang]: r };
      setReports(next);
      onUpdated(next);
    } catch (e: any) {
      setError(e.message || 'Could not save your rating');
    }
  };

  const c = report?.checks;
  const overallBox =
    report?.overall === 'match'
      ? { cls: 'bg-emerald-950/40 border-emerald-700/50 text-emerald-200', icon: <CheckCircle2 className="w-5 h-5 text-emerald-400" />, text: 'Measured as the same speaker as your recording' }
      : report?.overall === 'partial'
      ? { cls: 'bg-amber-950/40 border-amber-700/50 text-amber-200', icon: <AlertTriangle className="w-5 h-5 text-amber-400" />, text: 'Same speaker, with some measurable differences (see below)' }
      : { cls: 'bg-red-950/40 border-red-700/50 text-red-200', icon: <XCircle className="w-5 h-5 text-red-400" />, text: 'Does NOT match your recording closely enough' };

  const rows: { label: string; status: CheckStatus; value: string; detail: string }[] = c
    ? [
        {
          label: 'Speaker identity', status: c.speaker_similarity.status,
          value: c.speaker_similarity.value.toFixed(3),
          detail: `${c.speaker_similarity.explain} Your own voice vs itself (two parts of your recording): ${c.speaker_similarity.your_voice_vs_itself ?? 'n/a'}.`,
        },
        {
          label: 'Pitch', status: c.pitch.status,
          value: c.pitch.difference_semitones != null ? `${c.pitch.difference_semitones} st` : 'n/a',
          detail: `${c.pitch.explain} Clone ${c.pitch.generated_hz ?? '?'} Hz vs you ${c.pitch.original_hz ?? '?'} Hz.`,
        },
        {
          label: 'Intonation', status: c.intonation.status,
          value: c.intonation.variation_ratio != null ? `${c.intonation.variation_ratio}×` : 'n/a',
          detail: c.intonation.explain,
        },
        {
          label: 'Tone / timbre', status: c.timbre.status,
          value: `${c.timbre.difference_db} dB`,
          detail: `${c.timbre.explain} Your own recording varies by ${c.timbre.your_voice_vs_itself_db ?? 'n/a'} dB between parts.`,
        },
        { label: 'Pace', status: c.pace.status, value: `${c.pace.ratio}×`, detail: c.pace.explain },
        {
          label: 'Pronunciation', status: c.pronunciation.status,
          value: `${Math.round(c.pronunciation.character_error_rate * 100)}% errors`,
          detail: `${c.pronunciation.explain} Heard: “${c.pronunciation.transcript}”`,
        },
      ]
    : [];

  return (
    <div className="bg-slate-900/90 border border-brand-500/30 rounded-2xl p-5 shadow-2xl space-y-4 animate-fadeIn">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-sm font-bold text-white">
            <Activity className="w-4 h-4 text-brand-400" />
            Voice Match Check: {voice.voice_name}
          </div>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Generates a new sentence with your cloned voice and measures it against a different part of your original
            recording. Listen to both and give your own verdict, since your ears are the final test.
          </p>
        </div>
        <button onClick={onClose} className="text-slate-400 hover:text-slate-200"><X className="w-4 h-4" /></button>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        {LANGS.map((l) => (
          <button key={l.code} onClick={() => setLang(l.code)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition ${lang === l.code ? 'bg-brand-600 text-white border-brand-500' : 'bg-slate-950 text-slate-300 border-slate-800 hover:border-slate-600'}`}>
            {l.label}{reports[l.code] ? ' ✓' : ''}
          </button>
        ))}
        <button onClick={() => run()} disabled={running}
          className="ml-auto flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-bold border border-slate-700 disabled:opacity-50">
          <RefreshCw className={`w-3.5 h-3.5 ${running ? 'animate-spin' : ''}`} />
          {running ? 'Generating & measuring… (about 1–2 min on CPU)' : report ? 'Run again' : 'Run voice check'}
        </button>
      </div>

      {error && <div className="p-3 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs">{error}</div>}

      {!report && !running && (
        <div className="text-xs text-slate-400 p-4 rounded-xl border border-dashed border-slate-700">
          No check has been run for this language yet.
          {lang !== 'en' && ' Your recording is compared with speech in this language, so accent differences are expected if you recorded in another language.'}
        </div>
      )}

      {report && c && (
        <>
          <div className={`p-3 rounded-xl border flex items-center gap-2 text-xs font-semibold ${overallBox.cls}`}>
            {overallBox.icon}
            {overallBox.text}
            {!report.independent_comparison && (
              <span className="ml-2 text-[10px] font-normal opacity-80">(recording too short or voice made before this check existed — comparison may be optimistic; re-clone for a fair test)</span>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-1">
              <div className="text-[11px] font-bold text-sky-300">A · Your real voice (from your recording)</div>
              {report.original_clip_url && <AudioPlayer src={report.original_clip_url} />}
            </div>
            <div className="space-y-1">
              <div className="text-[11px] font-bold text-brand-300">B · Cloned voice saying new text</div>
              {report.generated_audio_url && <AudioPlayer src={report.generated_audio_url} />}
              <div className="text-[10px] text-slate-500">“{report.text}”</div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 divide-y divide-slate-800">
            {rows.map((r) => (
              <div key={r.label} className="p-3 flex items-start gap-3">
                <div className="w-28 shrink-0 text-xs font-semibold text-slate-200">{r.label}</div>
                <div className="w-24 shrink-0 font-mono text-xs text-slate-100">{r.value}</div>
                <div className="flex-1 text-[11px] text-slate-400">{r.detail}</div>
                <StatusChip s={r.status} />
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <span className="text-xs text-slate-300 font-semibold">Your listening verdict:</span>
            <button onClick={() => rate(true)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold border ${report.listening?.sounds_like_me === true ? 'bg-emerald-600 text-white border-emerald-500' : 'bg-slate-950 text-slate-300 border-slate-700 hover:border-emerald-600'}`}>
              <ThumbsUp className="w-3.5 h-3.5" /> Sounds like me
            </button>
            <button onClick={() => rate(false)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold border ${report.listening?.sounds_like_me === false ? 'bg-red-600 text-white border-red-500' : 'bg-slate-950 text-slate-300 border-slate-700 hover:border-red-600'}`}>
              <ThumbsDown className="w-3.5 h-3.5" /> Doesn't sound like me
            </button>
            {report.listening?.sounds_like_me === false && (
              <span className="text-[11px] text-amber-300">
                Tip: re-record 1–2 minutes of clear speech in a quiet room, ideally in the language you'll generate most.
              </span>
            )}
          </div>

          <div className="text-[10px] text-slate-500 flex items-start gap-1.5">
            <Info className="w-3 h-3 mt-0.5 shrink-0" />
            <span>
              Measured with: {report.method}. Engine: {report.provider} ({report.provider_voice_id}). Checked {new Date(report.created_at).toLocaleString()}.
              No AI clone is acoustically identical to a real voice; these numbers show how close this one is.
            </span>
          </div>
        </>
      )}
    </div>
  );
};
