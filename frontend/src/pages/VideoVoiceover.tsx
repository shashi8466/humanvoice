import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { VoiceProfile, Language, VideoProject, TranscriptSegment, isUsableVoice, NarrationMeta } from '../types';
import { useAuth } from '../contexts/AuthContext';
import { TrackMixerPlayer } from '../components/TrackMixerPlayer';
import { NarrationSectionsPanel } from '../components/NarrationSectionsPanel';
import {
  Video as VideoIcon,
  Upload,
  Globe,
  Mic2,
  Sliders,
  Volume2,
  Download,
  AlertCircle,
  Play,
  RotateCcw,
  Sparkles,
  Layers,
  FileText,
  CheckCircle2,
} from 'lucide-react';

interface VideoVoiceoverProps {
  onNavigate: (tab: string, meta?: any) => void;
  initialVoiceId?: string;
  /** Reopen a saved project (from Video Library) */
  initialProjectId?: string;
}

const fmtClock = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;

export const VideoVoiceover: React.FC<VideoVoiceoverProps> =({ onNavigate, initialVoiceId, initialProjectId }) => {
  const { refreshUser } = useAuth();

  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [languages, setLanguages] = useState<Language[]>([]);
  const [selectedVoiceId, setSelectedVoiceId] = useState<string>('');
  const [mode, setMode] = useState<'replace' | 'dubbing'>('replace');

  // Video Upload & Project State
  const [project, setProject] = useState<VideoProject | null>(null);
  const [uploading, setUploading] = useState(false);
  const [videoTitle, setVideoTitle] = useState('');

  // Mode A: Replace Narration State
  const [replacementText, setReplacementText] = useState(
    'This is the high-definition replacement voiceover narration synchronized with the visual presentation.'
  );
  const [narrationLanguage, setNarrationLanguage] = useState('en');
  const [mixBackgroundAudio, setMixBackgroundAudio] = useState(true);
  const [bgVolume, setBgVolume] = useState(0.2);
  const [voiceVolume, setVoiceVolume] = useState(1.0);
  const [narrationSpeed, setNarrationSpeed] = useState(1.0);
  const [startOffset, setStartOffset] = useState(0);
  const [sectionGap, setSectionGap] = useState(0.35);

  // Mode B: Multilingual Dubbing State
  const [dubTargetLang, setDubTargetLang] = useState('te'); // Telugu
  const [segments, setSegments] = useState<TranscriptSegment[]>([]);
  const [transcribing, setTranscribing] = useState(false);
  const [translating, setTranslating] = useState(false);
  const [dubbingJobId, setDubbingJobId] = useState<string | null>(null);
  const [jobProgress, setJobProgress] = useState<number>(0);
  const [includeSubtitles, setIncludeSubtitles] = useState(true);

  // General Status
  const [processing, setProcessing] = useState(false);
  const [finalVideoUrl, setFinalVideoUrl] = useState<string | null>(null);
  const [narrationAudioUrl, setNarrationAudioUrl] = useState<string | null>(null);
  const [narrationMeta, setNarrationMeta] = useState<NarrationMeta | null>(null);
  const [jobStage, setJobStage] = useState<string>('');
  const [jobEta, setJobEta] = useState<number | null>(null);
  const [jobStartedAt, setJobStartedAt] = useState<number | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [uploadProgress, setUploadProgress] = useState<{ sent: number; total: number } | null>(null);

  // Live elapsed-time counter while a job runs (progress only changes between steps)
  useEffect(() => {
    if (!processing || jobStartedAt == null) return;
    const t = setInterval(() => setElapsed(Math.round((Date.now() - jobStartedAt) / 1000)), 1000);
    return () => clearInterval(t);
  }, [processing, jobStartedAt]);

  // Lines the backend treats as editor directions (not spoken) - mirrors narration_pipeline.DIRECTION_LINE
  const directionLines = replacementText.split('\n').filter((l) =>
    /^\s*(?:\[[^\]]*\]|\((?:visual|scene|b-roll|on[- ]screen|music|sfx)[^)]*\)|(?:visuals?|scene|shot|on[- ]screen(?: text)?|b-?roll|camera|sfx|music|note|notes|cut to|transition)\s*:.*)\s*$/i.test(l)
  );
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    loadPrerequisites();
  }, []);

  // Reopen a saved project: restore video, script, actor voice, language, speed, timing and the export
  useEffect(() => {
    if (!initialProjectId) return;
    (async () => {
      try {
        const p = await api.getVideoProject(initialProjectId);
        setProject(p);
        setVideoTitle(p.title);
        setMode('replace');
        const m = p.narration_meta, d = p.narration_draft;
        const script = (m?.sections?.length ? m.sections.map((s) => s.text).join('\n\n') : m?.script) || d?.script;
        if (script) setReplacementText(script);
        const vId = m?.voice_profile_id || d?.voice_profile_id;
        if (vId) setSelectedVoiceId(vId);
        const lang = m?.language || d?.language;
        if (lang) setNarrationLanguage(lang);
        setNarrationSpeed(m?.speed ?? d?.speed ?? 1.0);
        setStartOffset(m?.timing?.offset ?? d?.offset ?? 0);
        setSectionGap(m?.timing?.gap ?? d?.gap ?? 0.35);
        if (d) {
          setMixBackgroundAudio(d.mix_background_audio);
          setBgVolume(d.background_volume);
          setVoiceVolume(d.voice_volume);
        }
        setFinalVideoUrl(p.final_video_url || null);
        setNarrationAudioUrl(p.narration_audio_url || null);
        setNarrationMeta(m || null);
      } catch (err: any) {
        setErrorMessage(err.message || 'Could not open the project');
      }
    })();
  }, [initialProjectId]);

  const loadPrerequisites = async () => {
    try {
      const [allVoices, lList] = await Promise.all([api.listVoices(), api.getLanguages()]);
      // Same voice-profile source of truth as TTS: only genuine, ready clones.
      const vList = allVoices.filter(isUsableVoice);
      setVoices(vList);
      setLanguages(lList);

      if (initialVoiceId && vList.some((v) => v.id === initialVoiceId)) {
        setSelectedVoiceId(initialVoiceId);
      } else if (vList.length > 0) {
        setSelectedVoiceId(vList[0].id);
      }
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to initialize studio dependencies');
    }
  };

  // 1. Upload Video
  const handleVideoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      setUploading(true);
      setErrorMessage(null);
      setFinalVideoUrl(null);
      setNarrationAudioUrl(null);
      setNarrationMeta(null);
      setSegments([]);

      setUploadProgress({ sent: 0, total: file.size });
      const res = await api.uploadVideo(file, videoTitle || file.name, (sent, total) => setUploadProgress({ sent, total }));
      const proj = await api.getVideoProject(res.project_id);
      setProject(proj);
      setVideoTitle(proj.title);
    } catch (err: any) {
      setErrorMessage(err.message || 'Video upload failed');
    } finally {
      setUploading(false);
      setUploadProgress(null);
    }
  };

  // 2. Mode A: Replace Narration Execution
  const handleReplaceNarration = async () => {
    if (!project || !selectedVoiceId || !replacementText.trim()) {
      setErrorMessage('Please provide video, select voice, and enter replacement script.');
      return;
    }

    try {
      setProcessing(true);
      setErrorMessage(null);
      setJobProgress(2);
      setJobStage('Starting…');
      setJobEta(null);
      setElapsed(0);
      setJobStartedAt(Date.now());

      // The exact script + the selected actor's voice profile; the backend verifies both.
      const start = await api.startReplaceNarration({
        project_id: project.id,
        voice_profile_id: selectedVoiceId,
        replacement_text: replacementText.trim(),
        language: narrationLanguage,
        mix_background_audio: mixBackgroundAudio,
        background_volume: bgVolume,
        voice_volume: voiceVolume,
        duck_background: true,
        include_original_audio: false,
        fit_mode: 'extend',
        speed: narrationSpeed,
        start_offset: startOffset,
        section_gap: sectionGap,
      });

      // Poll real progress until the verified MP4 exists
      for (;;) {
        await new Promise((r) => setTimeout(r, 1500));
        const j = await api.getJob(start.job_id);
        setJobProgress(j.progress);
        if (j.result_data?.stage) setJobStage(j.result_data.stage);
        if (j.result_data && 'eta_seconds' in j.result_data) setJobEta(j.result_data.eta_seconds ?? null);
        if (j.status === 'completed') {
          const r = j.result_data || {};
          setFinalVideoUrl(r.final_video_url);
          setNarrationAudioUrl(r.narration_audio_url || null);
          setNarrationMeta(r.narration_meta || null);
          break;
        }
        if (j.status === 'failed') {
          throw new Error(j.error_message || 'Narration export failed');
        }
      }
      await refreshUser();
    } catch (err: any) {
      setErrorMessage(err.message || 'Narration replacement failed');
    } finally {
      setProcessing(false);
      setJobStage('');
    }
  };

  // 3. Mode B: Auto Transcribe Video
  const handleTranscribe = async () => {
    if (!project) return;
    try {
      setTranscribing(true);
      setErrorMessage(null);
      const res = await api.transcribeVideo(project.id);
      setSegments(res.segments);
    } catch (err: any) {
      setErrorMessage(err.message || 'Transcription failed');
    } finally {
      setTranscribing(false);
    }
  };

  // 4. Mode B: Translate Segments
  const handleTranslate = async () => {
    if (!project || segments.length === 0) return;
    try {
      setTranslating(true);
      setErrorMessage(null);
      const res = await api.translateVideo({
        project_id: project.id,
        source_language: project.source_language || 'en',
        target_language: dubTargetLang,
        segments: segments,
      });
      setSegments(res.segments);
    } catch (err: any) {
      setErrorMessage(err.message || 'Translation failed');
    } finally {
      setTranslating(false);
    }
  };

  // 5. Mode B: Dub Video with Job Poll
  const handleDubVideo = async () => {
    if (!project || !selectedVoiceId || segments.length === 0) {
      setErrorMessage('Please transcribe, translate, and select a voice profile first.');
      return;
    }

    try {
      setProcessing(true);
      setErrorMessage(null);
      setJobProgress(10);

      const res = await api.dubVideo({
        project_id: project.id,
        voice_profile_id: selectedVoiceId,
        target_language: dubTargetLang,
        segments: segments,
        preserve_background_audio: mixBackgroundAudio,
        background_volume: bgVolume,
        voice_volume: voiceVolume,
        include_subtitles: includeSubtitles,
      });

      setDubbingJobId(res.job_id);

      // Poll job progress
      const interval = setInterval(async () => {
        try {
          const j = await api.getJob(res.job_id);
          setJobProgress(j.progress);
          if (j.status === 'completed') {
            clearInterval(interval);
            setProcessing(false);
            const updatedProj = await api.getVideoProject(project.id);
            setProject(updatedProj);
            if (updatedProj.final_video_url) {
              setFinalVideoUrl(updatedProj.final_video_url);
            }
            setNarrationAudioUrl(updatedProj.narration_audio_url || null);
            await refreshUser();
          } else if (j.status === 'failed') {
            clearInterval(interval);
            setProcessing(false);
            setErrorMessage(j.error_message || 'Video dubbing process failed.');
          }
        } catch {
          // ignore
        }
      }, 1500);
    } catch (err: any) {
      setProcessing(false);
      setErrorMessage(err.message || 'Dubbing job failed to schedule');
    }
  };

  const updateSegmentText = (index: number, newText: string) => {
    const updated = [...segments];
    updated[index].text = newText;
    setSegments(updated);
  };

  return (
    <div className="space-y-8 animate-fadeIn max-w-5xl mx-auto">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
          <VideoIcon className="w-6 h-6 text-fuchsia-400" />
          AI Video Voiceover & Dubbing Studio
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Replace video narration or automatically transcribe, translate, and dub videos in Telugu, English, Hindi, and 14+ languages with your cloned voice.
        </p>
      </div>

      {errorMessage && (
        <div className="p-4 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs flex items-center gap-3">
          <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      )}

      {/* Mode Selector Tabs */}
      <div className="flex rounded-2xl bg-slate-900 border border-slate-800 p-1.5 max-w-md">
        <button
          onClick={() => setMode('replace')}
          className={`flex-1 py-2.5 text-xs font-bold rounded-xl transition ${
            mode === 'replace'
              ? 'bg-gradient-to-r from-brand-600 to-fuchsia-600 text-white shadow-md'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          Mode A: Replace Narration
        </button>
        <button
          onClick={() => setMode('dubbing')}
          className={`flex-1 py-2.5 text-xs font-bold rounded-xl transition ${
            mode === 'dubbing'
              ? 'bg-gradient-to-r from-brand-600 to-fuchsia-600 text-white shadow-md'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          Mode B: Multilingual Dubbing
        </button>
      </div>

      {/* Step 1: Upload Video Box */}
      {!project ? (
        <div className="bg-slate-900/80 border border-slate-800 rounded-3xl p-8 shadow-2xl text-center space-y-4">
          <div className="border-2 border-dashed border-slate-700 hover:border-brand-500 rounded-2xl p-10 bg-slate-950/40 transition">
            <input
              type="file"
              accept="video/*"
              onChange={handleVideoUpload}
              id="video-upload-input"
              className="hidden"
            />
            <label htmlFor="video-upload-input" className="cursor-pointer block">
              <div className="w-14 h-14 mx-auto rounded-2xl bg-fuchsia-500/10 flex items-center justify-center text-fuchsia-400 mb-3">
                <VideoIcon className="w-7 h-7" />
              </div>
              <h3 className="text-base font-bold text-slate-100">
                {uploading
                  ? uploadProgress && uploadProgress.sent < uploadProgress.total
                    ? `Uploading… ${Math.round((100 * uploadProgress.sent) / Math.max(1, uploadProgress.total))}% (${(uploadProgress.sent / 1048576).toFixed(1)} / ${(uploadProgress.total / 1048576).toFixed(1)} MB)`
                    : 'Reading the video and extracting its audio…'
                  : 'Select Video to Dub or Voiceover'}
              </h3>
              <p className="text-xs text-slate-400 mt-1">MP4, MOV, MKV, AVI, WEBM up to 200MB</p>
            </label>
          </div>
        </div>
      ) : (
        /* Video Loaded Studio Workspace */
        <div className="space-y-6">
          {/* Video Preview Card */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 bg-slate-900 border border-slate-800 rounded-3xl p-6 shadow-xl">
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-300 flex items-center justify-between">
                <span>Original Video ({project.duration.toFixed(1)}s)</span>
                <button
                  onClick={() => setProject(null)}
                  className="text-[11px] text-slate-400 hover:text-red-400"
                >
                  Change Video
                </button>
              </div>
              <video
                src={project.original_video_url}
                controls
                className="w-full rounded-2xl bg-black aspect-video object-contain border border-slate-800"
                {...({ controlsList: 'nodownload' } as any)}
              />
              {project.media_info && (
                <div className="text-[10px] font-mono text-slate-500 flex flex-wrap gap-x-3 gap-y-1">
                  <span>{project.media_info.width}×{project.media_info.height}</span>
                  {project.media_info.fps > 0 && <span>{project.media_info.fps} fps</span>}
                  <span>{project.media_info.video_codec}</span>
                  <span>{project.media_info.has_audio
                    ? `audio: ${project.media_info.audio_codec} ${Math.round(project.media_info.audio_sample_rate / 1000)} kHz ${project.media_info.audio_channels === 1 ? 'mono' : project.media_info.audio_channels === 2 ? 'stereo' : `${project.media_info.audio_channels}ch`}`
                    : 'no audio track'}</span>
                  <span>{(project.media_info.file_size / 1024 / 1024).toFixed(1)} MB</span>
                </div>
              )}
            </div>

            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-300 flex items-center justify-between">
                <span>Exported Cloned Voiceover Video</span>
              </div>
              {processing && mode === 'replace' ? (
                <div className="w-full rounded-2xl bg-slate-950 aspect-video flex flex-col items-center justify-center text-slate-300 text-xs border border-brand-500/30 p-6 text-center gap-3">
                  <div className="w-full max-w-xs h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div className="h-full bg-brand-500 transition-all" style={{ width: `${jobProgress}%` }} />
                  </div>
                  <span className="font-semibold">{jobStage || 'Processing…'} ({jobProgress}%)</span>
                  <span className="text-[11px] text-slate-400">
                    Elapsed {fmtClock(elapsed)}
                    {jobEta != null && jobEta > 0 ? ` · about ${fmtClock(jobEta)} left` : ''}
                  </span>
                  <span className="text-[10px] text-slate-500">Voice generation runs on your CPU and can take a few minutes for a long script.</span>
                </div>
              ) : finalVideoUrl && narrationAudioUrl ? (
                <TrackMixerPlayer
                  key={`${project.id}:${narrationAudioUrl}`}
                  projectId={project.id}
                  finalVideoUrl={finalVideoUrl}
                  narrationMeta={narrationMeta}
                  downloadName={`${(project.title || 'video').replace(/\.[^.]+$/, '')}_cloned_voiceover.mp4`}
                  onExported={(url, meta) => { setFinalVideoUrl(url); if (meta) setNarrationMeta(meta); }}
                />
              ) : (
                <div className="w-full rounded-2xl bg-slate-950 aspect-video flex flex-col items-center justify-center text-slate-500 text-xs border border-dashed border-slate-800 p-4 text-center">
                  <VideoIcon className="w-8 h-8 mb-2 opacity-30 text-fuchsia-400" />
                  <span>The final MP4 with your cloned narration will appear here after Synchronize & Export.</span>
                </div>
              )}
            </div>
          </div>

          {/* Voice Profile & Mixer Controls */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
            {/* Cloned Voice Selector */}
            <div>
              <label className="block text-xs font-bold text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Mic2 className="w-3.5 h-3.5 text-brand-400" />
                Actor Cloned Voice
              </label>
              <select
                value={selectedVoiceId}
                onChange={(e) => setSelectedVoiceId(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-slate-100 font-semibold focus:outline-none focus:border-brand-500"
              >
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.voice_name} ({v.provider.toUpperCase()})
                  </option>
                ))}
              </select>
            </div>

            {/* Audio Mixing & Ducking Controls */}
            <div>
              <div className="flex justify-between text-xs text-slate-300 font-semibold mb-1">
                <span>Ducked BG Music Volume</span>
                <span className="font-mono text-brand-400 font-bold">{Math.round(bgVolume * 100)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={bgVolume}
                onChange={(e) => setBgVolume(parseFloat(e.target.value))}
                className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-brand-500 mt-2"
              />
              <label className="flex items-center gap-2 mt-2 cursor-pointer text-[11px] text-slate-400">
                <input
                  type="checkbox"
                  checked={mixBackgroundAudio}
                  onChange={(e) => setMixBackgroundAudio(e.target.checked)}
                  className="rounded border-slate-700 bg-slate-950 text-brand-500"
                />
                Keep background music (original speech removed)
              </label>
            </div>

            {/* Voice Volume */}
            <div>
              <div className="flex justify-between text-xs text-slate-300 font-semibold mb-1">
                <span>Voice Narration Volume</span>
                <span className="font-mono text-brand-400 font-bold">{Math.round(voiceVolume * 100)}%</span>
              </div>
              <input
                type="range"
                min={0.5}
                max={2.0}
                step={0.05}
                value={voiceVolume}
                onChange={(e) => setVoiceVolume(parseFloat(e.target.value))}
                className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-brand-500 mt-2"
              />
            </div>
          </div>

          {/* Mode A: Replace Narration Form */}
          {mode === 'replace' && (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-brand-400" />
                  Mode A: Replacement Script
                </h3>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-400">Language:</span>
                  <select
                    value={narrationLanguage}
                    onChange={(e) => setNarrationLanguage(e.target.value)}
                    className="bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1 text-xs text-slate-100 font-semibold"
                  >
                    {languages.map((l) => (
                      <option key={l.code} value={l.code}>
                        {l.flag} {l.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <textarea
                rows={12}
                value={replacementText}
                onChange={(e) => setReplacementText(e.target.value)}
                placeholder="Paste or write your narration. Separate paragraphs with a blank line - each becomes a section you can regenerate on its own. Punctuation controls the pauses."
                className="w-full min-h-[220px] resize-y bg-slate-950 border border-slate-800 rounded-xl p-4 text-sm text-slate-100 focus:outline-none focus:border-brand-500 transition leading-relaxed font-sans"
              />
              <div className="flex flex-wrap items-center gap-x-6 gap-y-3 text-[11px] text-slate-300">
                <span className="text-slate-500">
                  {replacementText.trim().length} characters · roughly {fmtClock(Math.max(10, replacementText.trim().length * 0.8))} to generate on this PC
                </span>
                <label className="flex items-center gap-2">Speed
                  <input type="range" min={0.7} max={1.3} step={0.05} value={narrationSpeed}
                    onChange={(e) => setNarrationSpeed(parseFloat(e.target.value))} className="w-28 accent-brand-500" />
                  <span className="font-mono w-10">{narrationSpeed.toFixed(2)}×</span>
                </label>
                <label className="flex items-center gap-2">Start delay
                  <input type="number" min={0} step={0.1} value={startOffset}
                    onChange={(e) => setStartOffset(Math.max(0, parseFloat(e.target.value) || 0))}
                    className="w-16 bg-slate-950 border border-slate-800 rounded px-2 py-0.5 text-slate-100" /> s
                </label>
                <label className="flex items-center gap-2">Pause between sections
                  <input type="number" min={0} step={0.05} value={sectionGap}
                    onChange={(e) => setSectionGap(Math.max(0, parseFloat(e.target.value) || 0))}
                    className="w-16 bg-slate-950 border border-slate-800 rounded px-2 py-0.5 text-slate-100" /> s
                </label>
              </div>

              {directionLines.length > 0 && (
                <div className="p-3 rounded-xl bg-sky-950/30 border border-sky-800/40 text-[11px] text-sky-200">
                  <span className="font-bold">Not spoken</span> (editor directions):
                  <ul className="list-disc pl-5 mt-1 space-y-0.5 text-sky-300/90">
                    {directionLines.map((l, i) => <li key={i}>{l.trim()}</li>)}
                  </ul>
                </div>
              )}

              <div className="flex items-center justify-between pt-2">
                <span className="text-xs text-slate-400">
                  Cost: <strong className="text-amber-400">50 Credits</strong>
                </span>

                <button
                  onClick={handleReplaceNarration}
                  disabled={processing || !replacementText.trim() || !selectedVoiceId}
                  className={`flex items-center gap-2 px-6 py-2.5 rounded-xl text-xs font-bold transition shadow-lg ${
                    !processing && replacementText.trim() && selectedVoiceId
                      ? 'bg-brand-600 hover:bg-brand-500 text-white shadow-brand-600/30 cursor-pointer'
                      : 'bg-slate-800 text-slate-500 cursor-not-allowed'
                  }`}
                >
                  {processing ? (
                    <>
                      <span className="animate-spin w-4 h-4 border-2 border-white border-t-transparent rounded-full" />
                      {jobStage ? `${jobProgress}% · ${jobStage}` : 'Processing...'}
                    </>
                  ) : (
                    <>
                      <VideoIcon className="w-4 h-4" />
                      Synchronize & Export MP4
                    </>
                  )}
                </button>
              </div>
            </div>
          )}

          {mode === 'replace' && project && narrationMeta?.sections?.length ? (
            <NarrationSectionsPanel
              projectId={project.id}
              meta={narrationMeta}
              busy={processing}
              onUpdated={(r) => {
                setFinalVideoUrl(r.final_video_url);
                setNarrationAudioUrl(r.narration_audio_url);
                setNarrationMeta(r.narration_meta);
              }}
            />
          ) : null}

          {/* Mode B: Multilingual Dubbing Pipeline */}
          {mode === 'dubbing' && (
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                  <h3 className="text-sm font-bold text-slate-100">
                    Mode B: Automatic Speech-to-Speech Multilingual Dubbing
                  </h3>
                  <p className="text-xs text-slate-400">
                    Transcribe audio, translate into Telugu, Hindi, or target language, and dub with cloned voice.
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={handleTranscribe}
                    disabled={transcribing}
                    className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition"
                  >
                    {transcribing ? 'Transcribing...' : '1. Transcribe Audio'}
                  </button>

                  <select
                    value={dubTargetLang}
                    onChange={(e) => setDubTargetLang(e.target.value)}
                    className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-100 font-semibold"
                  >
                    {languages.map((l) => (
                      <option key={l.code} value={l.code}>
                        {l.flag} {l.name} ({l.native})
                      </option>
                    ))}
                  </select>

                  <button
                    onClick={handleTranslate}
                    disabled={translating || segments.length === 0}
                    className="px-4 py-2 rounded-xl bg-brand-600/80 hover:bg-brand-600 text-white text-xs font-bold transition disabled:opacity-50"
                  >
                    {translating ? 'Translating...' : '2. Translate Segments'}
                  </button>
                </div>
              </div>

              {/* Segments Transcript Editor */}
              {segments.length > 0 ? (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-xs font-bold text-slate-300">
                    <span>Timed Speech Segments ({segments.length})</span>
                    <label className="flex items-center gap-1.5 text-[11px] text-slate-400 font-normal cursor-pointer">
                      <input
                        type="checkbox"
                        checked={includeSubtitles}
                        onChange={(e) => setIncludeSubtitles(e.target.checked)}
                        className="rounded border-slate-700 bg-slate-950 text-brand-500"
                      />
                      Embed Subtitles (.SRT)
                    </label>
                  </div>

                  <div className="max-h-72 overflow-y-auto space-y-2 pr-1">
                    {segments.map((seg, idx) => (
                      <div
                        key={seg.id || idx}
                        className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex items-start gap-3 text-xs"
                      >
                        <span className="font-mono text-brand-400 font-bold shrink-0 pt-1">
                          {seg.start.toFixed(1)}s - {seg.end.toFixed(1)}s
                        </span>
                        <input
                          type="text"
                          value={seg.text}
                          onChange={(e) => updateSegmentText(idx, e.target.value)}
                          className="flex-1 bg-transparent border-b border-transparent hover:border-slate-700 focus:border-brand-500 text-slate-200 focus:outline-none px-1 py-0.5"
                        />
                      </div>
                    ))}
                  </div>

                  <div className="pt-4 flex items-center justify-between border-t border-slate-800">
                    <span className="text-xs text-slate-400">
                      Cost: <strong className="text-amber-400">{Math.max(50, segments.length * 10)} Credits</strong>
                    </span>

                    <button
                      onClick={handleDubVideo}
                      disabled={processing || !selectedVoiceId}
                      className="flex items-center gap-2 px-7 py-3 rounded-xl bg-gradient-to-r from-brand-600 to-fuchsia-600 hover:from-brand-500 hover:to-fuchsia-500 text-white text-xs font-bold shadow-lg shadow-brand-600/30 transition transform hover:-translate-y-0.5 disabled:opacity-50"
                    >
                      {processing ? (
                        <>
                          <span className="animate-spin w-4 h-4 border-2 border-white border-t-transparent rounded-full" />
                          Dubbing in Progress ({jobProgress}%)...
                        </>
                      ) : (
                        <>
                          <VideoIcon className="w-4 h-4" />
                          Generate Multilingual Dubbed Video
                        </>
                      )}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="py-8 text-center text-slate-500 text-xs">
                  Click <strong>1. Transcribe Audio</strong> above to extract dialogue timestamps from your video.
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

