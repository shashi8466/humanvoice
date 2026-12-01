import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { AudioGeneration } from '../types';
import { Music, Trash2, Download, Search, Volume2 } from 'lucide-react';
import { AudioPlayer } from '../components/AudioPlayer';

export const AudioLibrary: React.FC = () => {
  const [generations, setGenerations] = useState<AudioGeneration[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  useEffect(() => {
    loadAudio();
  }, []);

  const loadAudio = async () => {
    try {
      setLoading(true);
      const data = await api.getTTSHistory();
      setGenerations(data);
    } catch (err) {
      console.error('Failed to load audio history:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm('Delete this generated audio recording?')) return;
    try {
      await api.deleteTTS(id);
      setGenerations(generations.filter((g) => g.id !== id));
    } catch (err: any) {
      alert(err.message || 'Failed to delete audio');
    }
  };

  const filtered = generations.filter(
    (g) =>
      g.title.toLowerCase().includes(search.toLowerCase()) ||
      g.voice_name.toLowerCase().includes(search.toLowerCase()) ||
      g.input_text.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-6 animate-fadeIn">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight flex items-center gap-2.5">
            <Music className="w-6 h-6 text-brand-400" />
            Audio Library
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Listen, search, and download all generated voiceovers and multilingual speech outputs.
          </p>
        </div>

        {/* Search */}
        <div className="relative w-full sm:w-64">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
          <input
            type="text"
            placeholder="Search audio..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-slate-900 border border-slate-800 rounded-xl pl-9 pr-4 py-2 text-xs text-slate-100 focus:outline-none focus:border-brand-500"
          />
        </div>
      </div>

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-xs animate-pulse">Loading audio library...</div>
      ) : filtered.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-slate-800 p-12 text-center bg-slate-900/40">
          <Volume2 className="w-12 h-12 mx-auto text-slate-600 mb-3" />
          <h3 className="text-sm font-bold text-slate-200">No generated audio files found</h3>
          <p className="text-xs text-slate-500 mt-1">Generated audio clips will appear here automatically.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((item) => (
            <div
              key={item.id}
              className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-lg space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-100">{item.title}</h3>
                  <div className="flex items-center gap-2 mt-0.5 text-[11px] text-slate-400">
                    <span className="font-semibold text-brand-400">{item.voice_name}</span>
                    <span>•</span>
                    <span className="px-1.5 py-0.2 rounded bg-slate-800 font-mono uppercase text-[10px] text-slate-300 font-bold">
                      {item.language}
                    </span>
                    <span>•</span>
                    <span>{new Date(item.created_at).toLocaleString()}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <a
                    href={item.audio_url}
                    download={`${item.title}.mp3`}
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition"
                  >
                    <Download className="w-3.5 h-3.5 text-brand-400" />
                    Download MP3
                  </a>
                  <button
                    onClick={() => handleDelete(item.id)}
                    className="p-1.5 rounded-lg text-slate-500 hover:text-red-400 hover:bg-slate-800 transition"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {/* Script excerpt */}
              <p className="text-xs text-slate-300 bg-slate-950/60 p-3 rounded-xl border border-slate-800/80 line-clamp-2">
                "{item.input_text}"
              </p>

              <AudioPlayer src={item.audio_url} duration={item.duration} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

