from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class TTSSettings(BaseModel):
    stability: float = Field(0.5, ge=0.0, le=1.0)
    similarity_boost: float = Field(0.75, ge=0.0, le=1.0)
    style: float = Field(0.0, ge=0.0, le=1.0)
    speed: float = Field(1.0, ge=0.5, le=2.0)


class TTSGenerateRequest(BaseModel):
    voice_profile_id: str
    # Long scripts are chunked server-side and joined; same voice ID + seed on every chunk.
    input_text: str = Field(..., min_length=1, max_length=50000)
    language: str = Field(..., description="Target language code: 'te', 'en', 'hi', etc.")
    title: Optional[str] = "Generated Voiceover"
    settings: Optional[TTSSettings] = TTSSettings()


class TTSResponse(BaseModel):
    id: str
    voice_profile_id: str
    voice_name: str
    title: str
    input_text: str
    language: str
    audio_url: str
    audio_format: str
    duration: float
    file_size_bytes: int
    status: str
    created_at: datetime
    model_id: Optional[str] = None

    class Config:
        from_attributes = True

