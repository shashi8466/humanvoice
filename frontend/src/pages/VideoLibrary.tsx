import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { VideoProject } from '../types';
import { Film, Trash2, Download, Play, Video as VideoIcon, ExternalLink } from 'lucide-react';
import { TrackMixerPlayer } from '../components/TrackMixerPlayer';

export const VideoLibrary: React.FC<{ onOpenProject?: (projectId: string) => void }> = ({ onOpenProject }) => {
  const [projects, setProjects] = useState<VideoProject[]>([]);
  const [loading, setLoading] = useState(true);
  const [activePreview, setActivePreview] = useState<string | null>(null);

  useEffect(() => {
    loadProjects();
  }, []);

  const loadProjects = async () => {
    try {
      setLoading(true);
      const data = await api.listVideoProjects();
      setProjects(data);
    } catch (err) {
      console.error('Failed to load video projects:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm('Delete this video project and associated renders?')) return;
    try {
      await api.deleteVideoProject(id);
      setProjects(projects.filter((p) => p.id !== id));
      if (activePreview === id) setActivePreview(null);
    } catch (err: any) {
      alert(err.message || 'Failed to delete video project');
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
          <Film className="w-6 h-6 text-fuchsia-400" />
          Video Library
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Review, preview, and download your dubbed and narrated MP4 video projects.
        </p>
      </div>

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-xs animate-pulse">Loading video library...</div>
      ) : projects.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-slate-800 p-12 text-center bg-slate-900/40">
          <VideoIcon className="w-12 h-12 mx-auto text-slate-600 mb-3" />
          <h3 className="text-sm font-bold text-slate-200">No video projects yet</h3>
          <p className="text-xs text-slate-500 mt-1">
            Dubbed and narrated videos will be safely stored and exportable here.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {projects.map((proj) => {
            const displayVideo = proj.final_video_url || proj.original_video_url;
            return (
              <div
                key={proj.id}
                className="bg-slate-900/80 border border-slate-800 rounded-2xl overflow-hidden shadow-xl flex flex-col justify-between"
              >
                {/* Video with live audio-track controls (original audio / cloned narration) */}
                <div className="relative bg-black">
                  {proj.final_video_url && proj.narration_audio_url ? (
                    <div className="p-3 bg-slate-950">
                      <TrackMixerPlayer
                        projectId={proj.id}
                        finalVideoUrl={proj.final_video_url}
                        narrationMeta={proj.narration_meta}
                        downloadName={`${proj.title.replace(/\.[^.]+$/, '')}_cloned_voiceover.mp4`}
                        onExported={(url, meta) =>
                          setProjects((ps) => ps.map((p) => (p.id === proj.id ? { ...p, final_video_url: url, narration_meta: meta ?? p.narration_meta } : p)))
                        }
                      />
                    </div>
                  ) : (
                    <video src={displayVideo} controls className="w-full aspect-video object-contain" />
                  )}
                  <div className="absolute top-3 left-3 flex items-center gap-1.5 pointer-events-none">
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full uppercase tracking-wider backdrop-blur-md ${
                        proj.processing_status === 'completed'
                          ? 'bg-emerald-500/80 text-white'
                          : proj.processing_status === 'processing'
                          ? 'bg-amber-500/80 text-white'
                          : 'bg-slate-800/80 text-slate-300'
                      }`}
                    >
                      {proj.final_video_url ? 'DUBBED MP4' : 'ORIGINAL'}
                    </span>
                  </div>
                </div>

                {/* Details */}
                <div className="p-5 space-y-3 flex-1 flex flex-col justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-slate-100 truncate">{proj.title}</h3>
                    <div className="flex flex-wrap items-center gap-2 mt-1 text-[11px] text-slate-400">
                      <span>Duration: {proj.duration.toFixed(1)}s</span>
                      <span>•</span>
                      <span className="font-semibold text-brand-400">
                        {proj.voice_name || 'Standard Voice'}
                      </span>
                      <span>•</span>
                      <span className="uppercase font-mono font-bold text-slate-300">
                        {proj.target_language || 'EN'}
                      </span>
                    </div>
                  </div>

                  <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between">
                    <span className="text-[10px] text-slate-500">
                      {new Date(proj.created_at).toLocaleDateString()}
                    </span>

                    <div className="flex items-center gap-2">
                      {onOpenProject && (
                        <button
                          onClick={() => onOpenProject(proj.id)}
                          title="Reopen in the studio to edit the script, regenerate sections, re-time or re-export"
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-bold border border-slate-700 transition"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                          Open in Studio
                        </button>
                      )}
                      {proj.final_video_url && !proj.narration_audio_url && (
                        <a
                          href={proj.final_video_url}
                          download={`${proj.title.replace(/\.[^.]+$/, '')}_cloned_voiceover.mp4`}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shadow-md shadow-brand-600/20 transition"
                        >
                          <Download className="w-3.5 h-3.5" />
                          Download MP4
                        </a>
                      )}

                      <button
                        onClick={() => handleDelete(proj.id)}
                        className="p-1.5 rounded-lg text-slate-500 hover:text-red-400 hover:bg-slate-800 transition"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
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

