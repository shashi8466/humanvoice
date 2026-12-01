from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class TranscriptSegment(BaseModel):
    id: Optional[str] = None
    start: float = Field(..., description="Start time in seconds")
    end: float = Field(..., description="End time in seconds")
    text: str = Field(..., description="Speech content")


class VideoUploadResponse(BaseModel):
    project_id: str
    title: str
    original_video_url: str
    duration: float
    file_size_bytes: int
    media_info: Optional[dict] = None


class TranscribeResponse(BaseModel):
    project_id: str
    detected_language: str
    duration: float
    segments: List[TranscriptSegment]


class TranslateRequest(BaseModel):
    project_id: str
    source_language: str
    target_language: str
    segments: List[TranscriptSegment]


class TranslateResponse(BaseModel):
    project_id: str
    source_language: str
    target_language: str
    segments: List[TranscriptSegment]


class DubRequest(BaseModel):
    project_id: str
    voice_profile_id: str
    target_language: str
    segments: List[TranscriptSegment]
    preserve_background_audio: bool = True
    background_volume: float = 0.2
    voice_volume: float = 1.0
    include_subtitles: bool = True


class ReplaceVoiceRequest(BaseModel):
    project_id: str
    voice_profile_id: str               # the selected ACTOR's saved cloned voice profile
    replacement_text: str = Field(..., min_length=1, max_length=20000)  # spoken EXACTLY as entered
    language: str
    # Background music/effects with the ORIGINAL SPEECH REMOVED (Demucs), ducked under the narration.
    mix_background_audio: bool = True
    background_volume: float = Field(0.2, ge=0.0, le=2.0)
    voice_volume: float = Field(1.0, ge=0.0, le=2.0)
    duck_background: bool = True
    # The untouched original audio INCLUDING the original dialogue (off by default when replacing speech).
    include_original_audio: bool = False
    original_volume: float = Field(0.2, ge=0.0, le=2.0)
    # If the narration is longer than the video: "extend" freezes the last frame; "trim" cuts the narration.
    fit_mode: str = Field("extend", pattern="^(extend|trim)$")
    # Speaking speed (1.0 = the actor's natural pace) and narration timing on the video timeline.
    speed: float = Field(1.0, ge=0.7, le=1.3)
    start_offset: float = Field(0.0, ge=0.0, le=600.0)   # seconds before the first section starts
    section_gap: float = Field(0.35, ge=0.0, le=10.0)    # pause between sections


class SectionRegenerateRequest(BaseModel):
    """Regenerate ONE narration section (optionally with edited text) without redoing the others."""
    text: Optional[str] = Field(None, min_length=1, max_length=2000)


class TimingRequest(BaseModel):
    """Re-time the narration without regenerating speech."""
    start_offset: float = Field(0.0, ge=0.0, le=600.0)
    section_gap: float = Field(0.35, ge=0.0, le=10.0)
    # Optional exact start time per section (None = follow the previous section + gap)
    section_starts: Optional[List[Optional[float]]] = None


class RemixRequest(BaseModel):
    """Re-export a finished project with a chosen audio mix (no speech regeneration)."""
    project_id: str
    include_original: bool = False
    include_narration: bool = True
    include_music: bool = True
    original_volume: float = Field(0.2, ge=0.0, le=2.0)
    narration_volume: float = Field(1.0, ge=0.0, le=2.0)
    music_volume: float = Field(0.3, ge=0.0, le=2.0)
    duck_music: bool = True
    fit_mode: str = Field("extend", pattern="^(extend|trim)$")


class VideoProjectResponse(BaseModel):
    id: str
    user_id: str
    title: str
    mode: str
    voice_profile_id: Optional[str] = None
    voice_name: Optional[str] = None
    source_language: Optional[str] = None
    target_language: Optional[str] = None
    original_video_url: str
    final_video_url: Optional[str] = None
    original_audio_url: Optional[str] = None
    narration_audio_url: Optional[str] = None
    music_audio_url: Optional[str] = None
    narration_meta: Optional[dict] = None
    media_info: Optional[dict] = None
    narration_draft: Optional[dict] = None
    transcript: List[TranscriptSegment] = []
    translated_transcript: List[TranscriptSegment] = []
    processing_status: str
    progress_percent: int
    duration: float
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

