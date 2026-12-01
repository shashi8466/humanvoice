from datetime import datetime
from typing import List, Optional, Any
from pydantic import BaseModel


class VoiceConsentCreate(BaseModel):
    consent_type: str = "owner_declaration"
    declaration_text: str
    verification_phrase: Optional[str] = None


class VoiceCreate(BaseModel):
    voice_name: str
    description: Optional[str] = None
    consent: VoiceConsentCreate


class VoiceUpdate(BaseModel):
    voice_name: Optional[str] = None
    description: Optional[str] = None
    avatar_url: Optional[str] = None


class AudioQualityMetrics(BaseModel):
    duration_seconds: float
    channels: int
    sample_rate_hz: int
    rms_db: float
    speech_detected: bool
    snr_rating: str  # excellent, good, fair, poor


class ShortSampleCheckResponse(BaseModel):
    duration_seconds: float
    speech_detected: bool
    quality_score: float  # 0.0 to 1.0
    quality_rating: str  # Excellent, Good, Warning, Insufficient
    noise_level: str  # Low, Moderate, High
    provider_name: str
    provider_minimum_seconds: float
    supported_for_instant_cloning: bool
    can_proceed: bool
    message: str
    recommendation: str


class EvaluateVoiceRequest(BaseModel):
    language: str = "en"
    text: Optional[str] = None  # custom test sentence; default per language


class ListeningVerdict(BaseModel):
    language: str = "en"
    sounds_like_me: bool
    note: Optional[str] = None


class VoiceResponse(BaseModel):
    id: str
    user_id: str
    voice_name: str
    provider: str
    provider_voice_id: str
    source_audio_path: Optional[str] = None
    supported_languages: List[str]
    consent_status: str
    status: str
    is_genuine_clone: bool = False
    is_test_voice: bool = False
    has_source_audio: bool = False
    accuracy_report: Optional[dict] = None
    avatar_url: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

