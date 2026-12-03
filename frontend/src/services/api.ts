import {
  AuthResponse,
  User,
  VoiceProfile,
  Language,
  ShortSampleCheck,
  AudioGeneration,
  VideoProject,
  CreditsData,
  UsageMetrics,
  TranscriptSegment,
  SettingsConfig,
  AccuracyReport,
  NarrationMeta
} from '../types';

import { apiBase, rewriteMedia } from './apiBase';

// Only administrators may see which engines/services power the app; everyone else gets neutral wording.
// Wording is scrubbed only while a non-admin user is signed in (setup/config messages stay readable otherwise).
let scrubMessages = false;
export function setAdminSession(isAdmin: boolean, signedIn = true) {
  scrubMessages = signedIn && !isAdmin;
}
function scrubForUser(msg: string): string {
  if (!scrubMessages) return msg;
  return msg
    .replace(/eleven\s?labs?/gi, 'the voice engine')
    .replace(/omni\s?voice/gi, 'the voice engine')
    .replace(/supabase|postgres(ql)?|sqlite/gi, 'the database')
    .replace(/(Settings|API key|API Key)[^.]*\./g, 'Please contact the administrator.');
}

function getAuthHeaders(): HeadersInit {
  const token = localStorage.getItem('voiceverse_token');
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (res.status === 401 && !/\/auth\/(login|register)/.test(res.url) && localStorage.getItem('voiceverse_token')) {
    // The saved session is no longer valid (expired, or the server's signing key changed): sign out cleanly.
    localStorage.removeItem('voiceverse_token');
    window.dispatchEvent(new Event('voiceverse:unauthorized'));
    throw new Error('Your session has expired. Please sign in again.');
  }
  if (!res.ok) {
    let errorMsg = `Request failed with status ${res.status}`;
    const raw = await res.text().catch(() => '');
    try {
      const err = JSON.parse(raw);
      errorMsg = err.detail || err.message || errorMsg;
    } catch {
      if (res.status >= 500) {
        // Not JSON: the app itself did not answer (crashed, not started, or a platform error page).
        const hint = raw.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 140);
        errorMsg =
          `The backend API did not respond (HTTP ${res.status}${hint ? `: ${hint}` : ''}). ` +
          'If you run VoiceVerse locally, make sure start_backend.bat or start_all.bat is running; ' +
          'if it is deployed, check the backend runtime logs and environment variables.';
      }
    }
    throw new Error(scrubForUser(typeof errorMsg === 'string' ? errorMsg : JSON.stringify(errorMsg)));
  }
  return rewriteMedia(await res.json());
}

export const api = {
  // Auth
  async login(email: string, password: string): Promise<AuthResponse> {
    const res = await fetch(`${apiBase()}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    return handleResponse<AuthResponse>(res);
  },

  async register(email: string, password: string, full_name?: string): Promise<AuthResponse> {
    const res = await fetch(`${apiBase()}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, full_name }),
    });
    return handleResponse<AuthResponse>(res);
  },

  async getMe(): Promise<User> {
    const res = await fetch(`${apiBase()}/auth/me`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<User>(res);
  },

  async updateMe(data: { full_name?: string; email?: string; current_password?: string; new_password?: string }): Promise<User> {
    const res = await fetch(`${apiBase()}/auth/me`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    return handleResponse<User>(res);
  },

  async forgotPassword(email: string): Promise<{ message: string }> {
    const res = await fetch(`${apiBase()}/auth/forgot-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email }),
    });
    return handleResponse<{ message: string }>(res);
  },

  // Voices
  async getLanguages(): Promise<Language[]> {
    const res = await fetch(`${apiBase()}/voices/meta/languages`);
    return handleResponse<Language[]>(res);
  },

  async uploadVoiceAudio(file: File): Promise<{
    file_path: string;
    audio_url: string;
    duration: number;
    speech_detected: boolean;
    quality_rating: string;
    noise_level: string;
  }> {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${apiBase()}/voices/upload`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: formData,
    });
    return handleResponse(res);
  },

  async recordVoiceAudio(blob: Blob): Promise<{
    file_path: string;
    audio_url: string;
    duration: number;
    speech_detected: boolean;
    quality_rating: string;
    noise_level: string;
  }> {
    const formData = new FormData();
    formData.append('file', blob, 'recorded_voice.webm');
    const res = await fetch(`${apiBase()}/voices/record`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: formData,
    });
    return handleResponse(res);
  },

  async checkShortSample(file: File | Blob, provider = 'default'): Promise<ShortSampleCheck> {
    const formData = new FormData();
    formData.append('file', file, 'sample.wav');
    formData.append('provider', provider);
    const res = await fetch(`${apiBase()}/voices/check-short-sample`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: formData,
    });
    return handleResponse<ShortSampleCheck>(res);
  },

  async cloneVoice(data: {
    voice_name: string;
    description?: string;
    audio_file_path: string;
    provider_name?: string;
    consent_type: string;
    declaration_text: string;
    verification_phrase?: string;
  }): Promise<VoiceProfile> {
    const formData = new FormData();
    formData.append('voice_name', data.voice_name);
    if (data.description) formData.append('description', data.description);
    formData.append('audio_file_path', data.audio_file_path);
    if (data.provider_name) formData.append('provider_name', data.provider_name);
    formData.append('consent_type', data.consent_type);
    formData.append('declaration_text', data.declaration_text);
    if (data.verification_phrase) formData.append('verification_phrase', data.verification_phrase);

    const res = await fetch(`${apiBase()}/voices/clone`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: formData,
    });
    return handleResponse<VoiceProfile>(res);
  },

  async syncVoiceToElevenLabs(id: string): Promise<VoiceProfile> {
    // Re-clones the profile from its stored original recording with the configured genuine
    // cloning provider (OmniVoice by default, or ElevenLabs if selected in Settings).
    const res = await fetch(`${apiBase()}/voices/${id}/sync`, {
      method: 'POST',
      headers: getAuthHeaders(),
    });
    return handleResponse<VoiceProfile>(res);
  },

  async listVoices(): Promise<VoiceProfile[]> {
    const res = await fetch(`${apiBase()}/voices`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<VoiceProfile[]>(res);
  },

  async getVoice(id: string): Promise<VoiceProfile> {
    const res = await fetch(`${apiBase()}/voices/${id}`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<VoiceProfile>(res);
  },

  async updateVoice(id: string, update: { voice_name?: string; description?: string }): Promise<VoiceProfile> {
    const res = await fetch(`${apiBase()}/voices/${id}`, {
      method: 'PATCH',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(update),
    });
    return handleResponse<VoiceProfile>(res);
  },

  async deleteVoice(id: string): Promise<{ message: string }> {
    const res = await fetch(`${apiBase()}/voices/${id}`, {
      method: 'DELETE',
      headers: getAuthHeaders(),
    });
    return handleResponse(res);
  },

  /** Measured voice accuracy check (generates a new sentence and compares it with the original). */
  async evaluateVoice(id: string, language = 'en', text?: string): Promise<AccuracyReport> {
    const res = await fetch(`${apiBase()}/voices/${id}/evaluate`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ language, text }),
    });
    return handleResponse<AccuracyReport>(res);
  },

  async recordListeningVerdict(id: string, language: string, sounds_like_me: boolean, note?: string): Promise<AccuracyReport> {
    const res = await fetch(`${apiBase()}/voices/${id}/listening`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ language, sounds_like_me, note }),
    });
    return handleResponse<AccuracyReport>(res);
  },

  async previewVoice(id: string, language = 'en'): Promise<{
    preview_url: string;
    provider: string;
    provider_voice_id: string;
    model_id: string;
    language: string;
  }> {
    const res = await fetch(`${apiBase()}/voices/${id}/preview?language=${encodeURIComponent(language)}`, {
      method: 'POST',
      headers: getAuthHeaders(),
    });
    return handleResponse(res);
  },

  // Text-To-Speech
  async generateTTS(payload: {
    voice_profile_id: string;
    input_text: string;
    language: string;
    title?: string;
    settings?: {
      stability: number;
      similarity_boost: number;
      style: number;
      speed: number;
    };
  }): Promise<AudioGeneration> {
    const res = await fetch(`${apiBase()}/tts/generate`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<AudioGeneration>(res);
  },

  async getTTSHistory(): Promise<AudioGeneration[]> {
    const res = await fetch(`${apiBase()}/tts/history`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<AudioGeneration[]>(res);
  },

  async deleteTTS(id: string): Promise<{ message: string }> {
    const res = await fetch(`${apiBase()}/tts/${id}`, {
      method: 'DELETE',
      headers: getAuthHeaders(),
    });
    return handleResponse(res);
  },

  // Video Voiceover Studio
  /**
   * Upload a video with real progress reporting (fetch() cannot report upload progress, so XHR is used).
   * onProgress(sentBytes, totalBytes) fires while the file is sent; the server then reads the video.
   */
  uploadVideo(file: File, title?: string, onProgress?: (sent: number, total: number) => void): Promise<{
    project_id: string;
    title: string;
    original_video_url: string;
    duration: number;
    file_size_bytes: number;
  }> {
    const formData = new FormData();
    formData.append('file', file);
    if (title) formData.append('title', title);
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${apiBase()}/video/upload`);
      const token = localStorage.getItem('voiceverse_token');
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(e.loaded, e.total);
      };
      xhr.onload = () => {
        let body: any = null;
        try { body = JSON.parse(xhr.responseText); } catch { /* non-JSON error page */ }
        if (xhr.status >= 200 && xhr.status < 300) resolve(rewriteMedia(body));
        else reject(new Error(body?.detail || `Upload failed (HTTP ${xhr.status})`));
      };
      xhr.onerror = () => reject(new Error('Upload was interrupted (network error). Please try again.'));
      xhr.onabort = () => reject(new Error('Upload was cancelled.'));
      xhr.send(formData);
    });
  },

  async transcribeVideo(project_id: string): Promise<{
    project_id: string;
    detected_language: string;
    duration: number;
    segments: TranscriptSegment[];
  }> {
    const formData = new FormData();
    formData.append('project_id', project_id);
    const res = await fetch(`${apiBase()}/video/transcribe`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: formData,
    });
    return handleResponse(res);
  },

  async translateVideo(payload: {
    project_id: string;
    source_language: string;
    target_language: string;
    segments: TranscriptSegment[];
  }): Promise<{
    project_id: string;
    source_language: string;
    target_language: string;
    segments: TranscriptSegment[];
  }> {
    const res = await fetch(`${apiBase()}/video/translate`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse(res);
  },

  async replaceNarration(payload: {
    project_id: string;
    voice_profile_id: string;
    replacement_text: string;
    language: string;
    mix_background_audio: boolean;
    background_volume: number;
    voice_volume: number;
  }): Promise<{
    project_id: string;
    final_video_url: string;
    original_audio_url?: string;
    narration_audio_url?: string;
    status: string;
  }> {
    const res = await fetch(`${apiBase()}/video/replace-narration`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse(res);
  },

  /**
   * Start the narration pipeline (selected actor voice speaks the exact script -> verified -> rendered MP4).
   * Poll getJob(job_id) for progress; result_data holds final_video_url + narration_meta when done.
   */
  async startReplaceNarration(payload: {
    project_id: string;
    voice_profile_id: string;
    replacement_text: string;
    language: string;
    mix_background_audio: boolean;
    background_volume: number;
    voice_volume: number;
    duck_background?: boolean;
    include_original_audio?: boolean;
    original_volume?: number;
    fit_mode?: 'extend' | 'trim';
    speed?: number;
    start_offset?: number;
    section_gap?: number;
  }): Promise<{ job_id: string; project_id: string; status: string }> {
    const res = await fetch(`${apiBase()}/video/replace-narration/start`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse(res);
  },

  /** Re-time the narration (start delay, pauses, per-section starts) and re-render. No new speech. */
  async retimeNarration(projectId: string, payload: {
    start_offset: number; section_gap: number; section_starts?: (number | null)[];
  }): Promise<{ final_video_url: string; narration_audio_url: string; narration_meta: NarrationMeta }> {
    const res = await fetch(`${apiBase()}/video/projects/${projectId}/timing`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse(res);
  },

  /** Regenerate ONE narration section (optionally with edited text). Returns a job to poll. */
  async regenerateSection(projectId: string, index: number, text?: string): Promise<{ job_id: string }> {
    const res = await fetch(`${apiBase()}/video/projects/${projectId}/sections/${index}/regenerate`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    return handleResponse(res);
  },

  /** Re-render the FINAL MP4 with a chosen audio mix (no speech regeneration). */
  async remixVideo(payload: {
    project_id: string;
    include_original: boolean;
    include_narration: boolean;
    include_music: boolean;
    original_volume: number;
    narration_volume: number;
    music_volume: number;
    duck_music: boolean;
    fit_mode?: 'extend' | 'trim';
  }): Promise<{ project_id: string; final_video_url: string; status: string; narration_meta?: NarrationMeta }> {
    const res = await fetch(`${apiBase()}/video/remix`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse(res);
  },

  async dubVideo(payload: {
    project_id: string;
    voice_profile_id: string;
    target_language: string;
    segments: TranscriptSegment[];
    preserve_background_audio: boolean;
    background_volume: number;
    voice_volume: number;
    include_subtitles: boolean;
  }): Promise<{
    job_id: string;
    project_id: string;
    status: string;
    message: string;
  }> {
    const res = await fetch(`${apiBase()}/video/dub`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse(res);
  },

  async listVideoProjects(): Promise<VideoProject[]> {
    const res = await fetch(`${apiBase()}/video/projects`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<VideoProject[]>(res);
  },

  async getVideoProject(id: string): Promise<VideoProject> {
    const res = await fetch(`${apiBase()}/video/projects/${id}`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<VideoProject>(res);
  },

  async deleteVideoProject(id: string): Promise<{ message: string }> {
    const res = await fetch(`${apiBase()}/video/projects/${id}`, {
      method: 'DELETE',
      headers: getAuthHeaders(),
    });
    return handleResponse(res);
  },

  async getJob(id: string): Promise<{
    id: string;
    job_type: string;
    status: string;
    progress: number;
    error_message?: string;
    result_data?: any;
  }> {
    const res = await fetch(`${apiBase()}/jobs/${id}`, {
      headers: getAuthHeaders(),
    });
    return handleResponse(res);
  },

  // Credits & Metrics
  async getCredits(): Promise<CreditsData> {
    const res = await fetch(`${apiBase()}/credits`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<CreditsData>(res);
  },

  async getUsage(): Promise<UsageMetrics> {
    const res = await fetch(`${apiBase()}/usage`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<UsageMetrics>(res);
  },

  // Settings & Provider Configuration
  async getSettings(): Promise<SettingsConfig> {
    const res = await fetch(`${apiBase()}/settings`, {
      headers: getAuthHeaders(),
    });
    return handleResponse<SettingsConfig>(res);
  },

  async updateSettings(data: {
    provider?: string;
    elevenlabs_api_key?: string;
    elevenlabs_model_id?: string;
    supabase_url?: string;
    supabase_project_id?: string;
    supabase_anon_key?: string;
    supabase_service_role_key?: string;
    database_url?: string;
  }): Promise<any> {
    const res = await fetch(`${apiBase()}/settings`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse(res);
  },

  async testApiKey(apiKey: string): Promise<{
    valid: boolean;
    tier?: string;
    character_count?: number;
    character_limit?: number;
    can_clone_voices?: boolean;
    error?: string;
  }> {
    const res = await fetch(`${apiBase()}/settings/test-key`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: apiKey }),
    });
    return handleResponse(res);
  },

  async testSupabaseKey(apiKey: string, supabaseUrl?: string): Promise<{ valid: boolean; message?: string; error?: string }> {
    const res = await fetch(`${apiBase()}/settings/test-supabase`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: apiKey, supabase_url: supabaseUrl }),
    });
    return handleResponse(res);
  },

  async testDatabaseUrl(databaseUrl: string): Promise<{ valid: boolean; message?: string; error?: string }> {
    const res = await fetch(`${apiBase()}/settings/test-db`, {
      method: 'POST',
      headers: { ...getAuthHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ database_url: databaseUrl }),
    });
    return handleResponse(res);
  },
};
