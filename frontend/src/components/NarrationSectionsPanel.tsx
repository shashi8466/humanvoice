import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { NarrationMeta, NarrationSection } from '../types';
import { AudioPlayer } from './AudioPlayer';
import { RefreshCw, Clock, CheckCircle2, AlertTriangle, ListOrdered } from 'lucide-react';

interface Props {
  projectId: string;
  meta: NarrationMeta;
  busy?: boolean;
  onUpdated: (r: { final_video_url: string; narration_audio_url: string; narration_meta: NarrationMeta }) => void;
}

const fmt = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;

/**
 * Narration sections: each part of the script was generated and verified on its own, so one section
 * can be edited + regenerated (others are reused), and the timing can be adjusted without new speech.
 */
export const NarrationSectionsPanel: React.FC<Props> = ({ projectId, meta, busy, onUpdated }) => {
  const sections: NarrationSection[] = meta.sections || [];
  const [texts, setTexts] = useState<string[]>(sections.map((s) => s.text));
  const [starts, setStarts] = useState<string[]>(sections.map((s) => (s.requested_start ?? '') + ''));
  const [offset, setOffset] = useState(meta.timing?.offset ?? 0);
  const [gap, setGap] = useState(meta.timing?.gap ?? 0.35);
  const [working, setWorking] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTexts(sections.map((s) => s.text));
    setStarts(sections.map((s) => (s.requested_start ?? '') + ''));
    setOffset(meta.timing?.offset ?? 0);
    setGap(meta.timing?.gap ?? 0.35);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meta]);

  if (!sections.length) return null;
  const locked = busy || working !== null;

  const regenerate = async (i: number) => {
    try {
      setError(null);
      setWorking(`Section ${i + 1}: starting…`);
      const { job_id } = await api.regenerateSection(projectId, i, texts[i].trim() !== sections[i].text ? texts[i].trim() : undefined);
      for (;;) {
        await new Promise((r) => setTimeout(r, 1500));
        const j = await api.getJob(job_id);
        if (j.result_data?.stage) setWorking(`${j.result_data.stage} (${j.progress}%)`);
        if (j.status === 'completed') {
          onUpdated(j.result_data);
          break;
        }
        if (j.status === 'failed') throw new Error(j.error_message || 'Section regeneration failed');
      }
    } catch (e: any) {
      setError(e.message || 'Section regeneration failed');
    } finally {
      setWorking(null);
    }
  };

  const applyTiming = async () => {
    try {
      setError(null);
      setWorking('Re-timing the narration and re-rendering…');
      const res = await api.retimeNarration(projectId, {
        start_offset: Number(offset) || 0,
        section_gap: Number(gap) || 0,
        section_starts: starts.map((v) => (v.trim() === '' ? null : Math.max(0, parseFloat(v)))),
      });
      onUpdated(res);
    } catch (e: any) {
      setError(e.message || 'Re-timing failed');
    } finally {
      setWorking(null);
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5 shadow-xl space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="text-sm font-bold text-white flex items-center gap-2">
          <ListOrdered className="w-4 h-4 text-brand-400" /> Narration sections ({sections.length})
        </div>
        <div className="flex items-end gap-3 text-[11px] text-slate-300">
          <label className="flex flex-col gap-1">Start delay (s)
            <input type="number" min={0} step={0.1} value={offset} disabled={locked}
              onChange={(e) => setOffset(parseFloat(e.target.value))}
              className="w-20 bg-slate-950 border border-slate-800 rounded-lg px-2 py-1 text-slate-100" />
          </label>
          <label className="flex flex-col gap-1">Pause between (s)
            <input type="number" min={0} step={0.05} value={gap} disabled={locked}
              onChange={(e) => setGap(parseFloat(e.target.value))}
              className="w-20 bg-slate-950 border border-slate-800 rounded-lg px-2 py-1 text-slate-100" />
          </label>
          <button onClick={applyTiming} disabled={locked}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-bold border border-slate-700 disabled:opacity-50">
            <Clock className="w-3.5 h-3.5" /> Apply timing
          </button>
        </div>
      </div>

      {working && <div className="text-[11px] text-brand-300 flex items-center gap-2"><RefreshCw className="w-3.5 h-3.5 animate-spin" /> {working}</div>}
      {error && <div className="p-3 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs">{error}</div>}

      <div className="space-y-3">
        {sections.map((s, i) => {
          const ok = s.verification?.passed;
          const changed = texts[i]?.trim() !== s.text;
          return (
            <div key={i} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2">
              <div className="flex items-center gap-2 text-[11px] text-slate-400 flex-wrap">
                <span className="font-bold text-slate-200">Section {i + 1}</span>
                <span className="font-mono">{fmt(s.start)} – {fmt(s.end)} ({s.duration.toFixed(1)}s)</span>
                {ok ? (
                  <span className="flex items-center gap-1 text-emerald-300"><CheckCircle2 className="w-3 h-3" /> verified</span>
                ) : ok === null ? (
                  <span className="text-amber-300">not verified</span>
                ) : (
                  <span className="flex items-center gap-1 text-red-300"><AlertTriangle className="w-3 h-3" /> check failed</span>
                )}
                {s.adjusted && <span className="text-amber-300">start moved later to avoid overlapping the previous section</span>}
                <label className="ml-auto flex items-center gap-1">Start at (s)
                  <input type="number" min={0} step={0.1} placeholder="auto" value={starts[i] ?? ''} disabled={locked}
                    onChange={(e) => setStarts(starts.map((v, k) => (k === i ? e.target.value : v)))}
                    className="w-20 bg-slate-900 border border-slate-800 rounded px-2 py-0.5 text-slate-100" />
                </label>
              </div>
              <textarea value={texts[i] ?? ''} disabled={locked} rows={2}
                onChange={(e) => setTexts(texts.map((v, k) => (k === i ? e.target.value : v)))}
                className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-brand-500" />
              <div className="flex items-center gap-2">
                {s.audio_url && <div className="flex-1 min-w-0"><AudioPlayer src={s.audio_url} /></div>}
                <button onClick={() => regenerate(i)} disabled={locked || !texts[i]?.trim()}
                  className="shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-brand-600 hover:bg-brand-500 text-white text-[11px] font-bold disabled:opacity-50">
                  <RefreshCw className="w-3.5 h-3.5" /> {changed ? 'Regenerate with edits' : 'Regenerate'}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
