export interface User {
  id: string;
  email: string;
  full_name?: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
  available_credits: number;
  is_admin?: boolean;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface VoiceProfile {
  id: string;
  user_id: string;
  voice_name: string;
  provider: string;
  provider_voice_id: string;
  source_audio_path?: string;
  supported_languages: string[];
  consent_status: string;
  /** ready | not_cloned | provider_missing */
  status: string;
  /** True only when a real provider cloned this voice from the user's recording. */
  is_genuine_clone: boolean;
  is_test_voice: boolean;
  has_source_audio: boolean;
  /** Measured accuracy reports keyed by language code */
  accuracy_report?: Record<string, AccuracyReport> | null;
  avatar_url?: string;
  description?: string;
  created_at: string;
  updated_at: string;
}

/** FFprobe details of an uploaded video. */
export interface MediaInfo {
  duration: number; has_video: boolean; width: number; height: number; fps: number; video_codec: string | null;
  has_audio: boolean; audio_codec: string | null; audio_sample_rate: number; audio_channels: number;
  container: string | null; bit_rate: number; file_size: number;
}

/** One independently generated + verified piece of the narration, placed on the video timeline. */
export interface NarrationSection {
  index: number;
  text: string;
  audio_url: string | null;
  duration: number;
  start: number;
  end: number;
  requested_start: number | null;
  adjusted: boolean;
  verification: { passed: boolean | null; character_error_rate?: number; transcript?: string; takes?: { take: number; passed: boolean | null }[] };
}

/** What the exported narration contains and how it was verified (backend narration_pipeline.py). */
export interface NarrationMeta {
  sections?: NarrationSection[];
  timing?: { offset: number; gap: number };
  speed?: number;
  script: string;
  language: string;
  voice_profile_id: string;
  voice_name: string;
  provider: string;
  provider_voice_id: string;
  narration_seconds: number;
  video_seconds: number;
  extended_by: number;
  fit_mode: 'extend' | 'trim';
  background_available: boolean;
  script_verification: {
    passed: boolean | null;
    transcript?: string;
    character_error_rate?: number;
    sentences_total?: number;
    sentences_spoken?: number;
    missing_sentences?: string[];
    error?: string;
  };
  file_verification?: { duration: number; video_codec: string; audio_codec: string | null; audio_peak_db?: number };
  mix?: {
    include_narration: boolean; include_music: boolean; include_original: boolean;
    narration_volume: number; music_volume: number; original_volume: number; duck_music: boolean;
  };
}

export type CheckStatus ='good' | 'warning' | 'mismatch' | 'unknown';

/** Measured voice-accuracy report (backend voice_eval.py). All numbers are real measurements. */
export interface AccuracyReport {
  overall: 'match' | 'partial' | 'mismatch';
  independent_comparison: boolean;
  text: string;
  language: string;
  original_clip_url?: string;
  generated_audio_url?: string;
  provider: string;
  provider_voice_id: string;
  model_id?: string;
  created_at: string;
  seconds?: number;
  method: string;
  issues: string[];
  checks: {
    speaker_similarity: { value: number; your_voice_vs_itself: number | null; threshold: number; status: CheckStatus; explain: string };
    pitch: { generated_hz: number | null; original_hz: number | null; difference_semitones: number | null; status: CheckStatus; explain: string };
    intonation: { variation_ratio: number | null; status: CheckStatus; explain: string };
    timbre: { difference_db: number; your_voice_vs_itself_db: number | null; status: CheckStatus; explain: string };
    pace: { ratio: number; status: CheckStatus; explain: string };
    pronunciation: { character_error_rate: number; transcript: string; status: CheckStatus; explain: string };
  };
  listening?: { sounds_like_me: boolean; note?: string; at: string };
}

/** A voice that can actually be used for Preview / TTS / Video. */
export const isUsableVoice = (v: VoiceProfile) => v.is_genuine_clone && v.status === 'ready';

export interface Language {
  code: string;
  name: string;
  native: string;
  flag: string;
}

export interface ShortSampleCheck {
  duration_seconds: number;
  speech_detected: boolean;
  quality_score: number;
  quality_rating: 'Excellent' | 'Good' | 'Warning' | 'Insufficient';
  noise_level: string;
  provider_name: string;
  provider_minimum_seconds: number;
  supported_for_instant_cloning: boolean;
  can_proceed: boolean;
  message: string;
  recommendation: string;
}

export interface AudioGeneration {
  id: string;
  voice_profile_id: string;
  voice_name: string;
  title: string;
  input_text: string;
  language: string;
  audio_url: string;
  audio_format: string;
  duration: number;
  file_size_bytes: number;
  status: string;
  created_at: string;
  model_id?: string;
}

export interface TranscriptSegment {
  id?: string;
  start: number;
  end: number;
  text: string;
}

export interface VideoProject {
  id: string;
  user_id: string;
  title: string;
  mode: 'replace_voice' | 'dubbing';
  voice_profile_id?: string;
  voice_name?: string;
  source_language?: string;
  target_language?: string;
  original_video_url: string;
  final_video_url?: string;
  /** Original audio extracted from the uploaded video */
  original_audio_url?: string;
  /** Generated cloned-voice narration / dub track */
  narration_audio_url?: string;
  /** Original background music/effects with the original speech removed */
  music_audio_url?: string;
  narration_meta?: NarrationMeta | null;
  media_info?: MediaInfo | null;
  /** Script / actor / language / speed / timing saved when generation started (reopen & regenerate) */
  narration_draft?: {
    script: string; voice_profile_id: string; language: string; speed: number; offset: number; gap: number;
    mix_background_audio: boolean; background_volume: number; voice_volume: number;
  } | null;
  transcript: TranscriptSegment[];
  translated_transcript: TranscriptSegment[];
  processing_status: 'pending' | 'processing' | 'completed' | 'failed';
  progress_percent: number;
  duration: number;
  created_at: string;
  updated_at: string;
}

export interface CreditsData {
  available_credits: number;
  used_credits: number;
  total_credits: number;
  tier: string;
  updated_at: string;
}

export interface UsageMetrics {
  voices_count: number;
  audio_generations_count: number;
  video_projects_count: number;
  available_credits: number;
  used_credits: number;
  tier: string;
}

export interface SettingsConfig {
  provider: string;
  elevenlabs_api_key_configured: boolean;
  elevenlabs_api_key_masked: string;
  elevenlabs_model_id: string;
  connection_status: 'connected' | 'unconfigured' | 'invalid_key' | 'error';
  user_info?: {
    valid: boolean;
    tier: string;
    character_count: number;
    character_limit: number;
    can_clone_voices: boolean;
  };
  error_message?: string;
  supabase_url?: string;
  supabase_project_id?: string;
  supabase_anon_key_configured?: boolean;
  supabase_anon_key_masked?: string;
  supabase_service_role_key_configured?: boolean;
  database_type?: string;
  database_url_masked?: string;
}
