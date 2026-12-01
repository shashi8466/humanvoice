import React, { useEffect, useRef, useState } from 'react';
import { Download, Film, Mic2, Music, Volume2, VolumeX, AlertCircle, CheckCircle2, Loader2 } from 'lucide-react';
import { api } from '../services/api';
import { NarrationMeta } from '../types';

interface TrackMixerPlayerProps {
  projectId: string;
  /** The rendered final MP4 (this is what plays AND what downloads). */
  finalVideoUrl: string;
  narrationMeta?: NarrationMeta | null;
  downloadName?: string;
  onExported?: (finalVideoUrl: string, meta?: NarrationMeta) => void;
}

const RERENDER_DEBOUNCE_MS = 900;

/**
 * Plays the ACTUAL rendered MP4 (original visuals + embedded cloned narration + chosen mix).
 * Track switches re-render the final MP4 on the server (fast: video stream is copied, no speech
 * regeneration) and the player reloads the new file - so what you hear is exactly what you download.
 */
export const TrackMixerPlayer: React.FC<TrackMixerPlayerProps> = ({
  projectId, finalVideoUrl, narrationMeta, downloadName = 'cloned_voiceover.mp4', onExported,
}) => {
  const mix = narrationMeta?.mix;
  const [narrationOn, setNarrationOn] = useState(mix?.include_narration ?? true);
  const [musicOn, setMusicOn] = useState(mix?.include_music ?? true);
  const [originalOn, setOriginalOn] = useState(mix?.include_original ?? false);
  const [narrationVolume, setNarrationVolume] = useState(mix?.narration_volume ?? 1.0);
  const [musicVolume, setMusicVolume] = useState(mix?.music_volume ?? 0.3);
  const [originalVolume, setOriginalVolume] = useState(mix?.original_volume ?? 0.2);
  const [duck, setDuck] = useState(mix?.duck_music ?? true);

  const [src, setSrc] = useState(finalVideoUrl);
  const [meta, setMeta] = useState<NarrationMeta | null | undefined>(narrationMeta);
  const [rendering, setRendering] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const resumeAt = useRef<number>(0);

  // Signature of the mix that the CURRENT final MP4 was rendered with. A re-render happens only when
  // the user's settings differ from it - never on mount, never on React StrictMode's double effect run,
  // never because the parent passed a new URL. (Previously a "first run" flag was defeated by StrictMode
  // and every export remounted the player, which re-rendered again: an endless loop.)
  const sigOf = (m: { n: boolean; mu: boolean; o: boolean; nv: number; mv: number; ov: number; d: boolean }) =>
    `${m.n}|${m.mu}|${m.o}|${m.nv.toFixed(2)}|${m.mv.toFixed(2)}|${m.ov.toFixed(2)}|${m.d}`;
  const renderedSig = useRef(sigOf({
    n: mix?.include_narration ?? true, mu: mix?.include_music ?? true, o: mix?.include_original ?? false,
    nv: mix?.narration_volume ?? 1.0, mv: mix?.music_volume ?? 0.3, ov: mix?.original_volume ?? 0.2, d: mix?.duck_music ?? true,
  }));
  const wantedSig = sigOf({ n: narrationOn, mu: musicOn, o: originalOn, nv: narrationVolume, mv: musicVolume, ov: originalVolume, d: duck });

  // A genuinely new export from the parent (e.g. a new Synchronize run) replaces the player's file.
  useEffect(() => {
    if (!finalVideoUrl || src.split('?')[0] === finalVideoUrl.split('?')[0]) return;
    setSrc(finalVideoUrl);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finalVideoUrl]);
  useEffect(() => setMeta(narrationMeta), [narrationMeta]);

  // Settings changed by the user -> re-render the real MP4 once (debounced so slider drags make one render)
  useEffect(() => {
    if (wantedSig === renderedSig.current) return;
    let cancelled = false;
    const t = setTimeout(async () => {
      const sig = wantedSig;
      try {
        setRendering(true);
        setError(null);
        resumeAt.current = videoRef.current?.currentTime || 0;
        const res = await api.remixVideo({
          project_id: projectId,
          include_narration: narrationOn, include_music: musicOn, include_original: originalOn,
          narration_volume: narrationVolume, music_volume: musicVolume, original_volume: originalVolume,
          duck_music: duck, fit_mode: narrationMeta?.fit_mode || 'extend',
        });
        renderedSig.current = sig;
        if (cancelled) return;
        setSrc(`${res.final_video_url}?v=${Date.now()}`);
        if (res.narration_meta) setMeta(res.narration_meta);
        onExported?.(res.final_video_url, res.narration_meta);
      } catch (e: any) {
        renderedSig.current = sig; // don't retry a failing mix in a loop; the user can change it again
        if (!cancelled) setError(e.message || 'Re-render failed');
      } finally {
        if (!cancelled) setRendering(false);
      }
    }, RERENDER_DEBOUNCE_MS);
    return () => { cancelled = true; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantedSig]);

  // If the file this player holds was replaced by a newer export (404), load the project's current one.
  // Tried once per URL so a genuinely broken file cannot loop.
  const recoveredFrom = useRef<string | null>(null);
  const recoverMissingVideo = async () => {
    if (recoveredFrom.current === src) return;
    recoveredFrom.current = src;
    try {
      resumeAt.current = videoRef.current?.currentTime || 0;
      const p = await api.getVideoProject(projectId);
      if (p.final_video_url && p.final_video_url.split('?')[0] !== src.split('?')[0]) {
        setSrc(`${p.final_video_url}?v=${Date.now()}`);
        if (p.narration_meta) setMeta(p.narration_meta);
      } else {
        setError('The exported video could not be loaded. Click Synchronize & Export to render it again.');
      }
    } catch {
      setError('The exported video could not be loaded. Check that the backend is running.');
    }
  };

  const v = meta?.script_verification;
  const trackRow = (opts: {
    icon: React.ReactNode; label: string; hint: string; on: boolean; setOn: (b: boolean) => void;
    volume: number; setVolume: (n: number) => void; accent: string; max?: number;
  }) => (
    <div className={`p-3 rounded-xl border transition ${opts.on ? 'bg-slate-900 border-slate-700' : 'bg-slate-950/60 border-slate-800 opacity-70'}`}>
      <div className="flex items-center gap-3">
        <button type="button" onClick={() => opts.setOn(!opts.on)} disabled={rendering}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-bold shrink-0 transition ${opts.on ? `${opts.accent} text-white` : 'bg-slate-800 text-slate-400'}`}>
          {opts.on ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
          {opts.on ? 'ON' : 'OFF'}
        </button>
        <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200 min-w-0 flex-1">
          {opts.icon}
          <span className="truncate">{opts.label}</span>
        </span>
        <input type="range" min={0} max={opts.max ?? 1} step={0.05} value={opts.volume} disabled={!opts.on || rendering}
          onChange={(e) => opts.setVolume(parseFloat(e.target.value))} className="w-28 accent-brand-500" />
        <span className="font-mono text-[11px] text-slate-400 w-10 text-right">{Math.round(opts.volume * 100)}%</span>
      </div>
      <div className="text-[10px] text-slate-500 mt-1 pl-1">{opts.hint}</div>
    </div>
  );

  return (
    <div className="space-y-3">
      <div className="relative">
        <video
          ref={videoRef} key={src} src={src} controls className="w-full rounded-xl bg-black aspect-video"
          {...({ controlsList: 'nodownload' } as any)}
          onLoadedMetadata={(e) => {
            if (resumeAt.current) (e.target as HTMLVideoElement).currentTime = resumeAt.current;
          }}
          onError={recoverMissingVideo}
        />
        {rendering && (
          <div className="absolute inset-0 rounded-xl bg-black/60 flex items-center justify-center text-xs text-white gap-2">
            <Loader2 className="w-4 h-4 animate-spin" /> Re-rendering the final MP4 with your audio mix…
          </div>
        )}
      </div>

      {meta && (
        <div className="text-[11px] p-2.5 rounded-lg bg-slate-950/70 border border-slate-800 space-y-1">
          <div className="text-slate-300">
            Narrated by <span className="font-bold text-brand-300">{meta.voice_name}</span>
            <span className="text-slate-500"> ({meta.provider} · {meta.provider_voice_id})</span> · narration {meta.narration_seconds}s
            {meta.extended_by > 0 && <span className="text-amber-300"> · video extended by {meta.extended_by}s (last frame held) so no words are cut</span>}
          </div>
          {v && (
            <div className={v.passed ? 'text-emerald-300 flex items-center gap-1' : v.passed === null ? 'text-amber-300' : 'text-red-300'}>
              {v.passed ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
              {v.passed
                ? `Script verified: ${v.sentences_spoken}/${v.sentences_total} sentences recognised in the narration`
                : v.passed === null ? `Script check unavailable (${v.error})` : 'Script verification failed'}
            </div>
          )}
        </div>
      )}

      <div className="space-y-2">
        <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">Audio tracks in the final MP4</div>
        {trackRow({
          icon: <Mic2 className="w-3.5 h-3.5 text-brand-400" />, label: 'Cloned voice narration', accent: 'bg-brand-600',
          hint: 'Your selected actor speaking the exact script.',
          on: narrationOn, setOn: setNarrationOn, volume: narrationVolume, setVolume: setNarrationVolume, max: 1.5,
        })}
        {trackRow({
          icon: <Music className="w-3.5 h-3.5 text-emerald-400" />, label: 'Background music & effects', accent: 'bg-emerald-600',
          hint: 'Original background with the original speech removed (AI source separation).',
          on: musicOn, setOn: setMusicOn, volume: musicVolume, setVolume: setMusicVolume,
        })}
        <label className="flex items-center gap-2 text-[11px] text-slate-400 pl-1">
          <input type="checkbox" checked={duck} onChange={(e) => setDuck(e.target.checked)} disabled={rendering || !musicOn} />
          Lower the background automatically while the narration speaks (ducking)
        </label>
        {trackRow({
          icon: <Film className="w-3.5 h-3.5 text-sky-400" />, label: 'Original audio (incl. original dialogue)', accent: 'bg-sky-600',
          hint: 'The untouched original soundtrack. Keep OFF to fully replace the original speech.',
          on: originalOn, setOn: setOriginalOn, volume: originalVolume, setVolume: setOriginalVolume,
        })}
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-red-400 shrink-0" /> {error}
        </div>
      )}
      {!narrationOn && (
        <div className="text-[11px] text-amber-300">The cloned narration is OFF, so the downloaded MP4 will not contain it.</div>
      )}

      <a
        href={src} download={downloadName}
        onClick={(e) => rendering && e.preventDefault()}
        className={`flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-white text-xs font-bold shadow-lg transition ${rendering ? 'bg-slate-700 cursor-wait' : 'bg-brand-600 hover:bg-brand-500 shadow-brand-600/30'}`}
      >
        <Download className="w-4 h-4" />
        Download Cloned Voiceover MP4
      </a>
    </div>
  );
};
