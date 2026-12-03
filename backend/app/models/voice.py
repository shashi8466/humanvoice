import uuid
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.db_types import GUID


def generate_uuid():
    return str(uuid.uuid4())


class VoiceProfile(Base):
    __tablename__ = "voice_profiles"

    id = Column(GUID, primary_key=True, default=generate_uuid)
    user_id = Column(GUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    voice_name = Column(String(100), nullable=False)
    provider = Column(String(50), default="elevenlabs", nullable=False)
    provider_voice_id = Column(String(255), nullable=False)
    source_audio_path = Column(Text, nullable=True)
    supported_languages = Column(JSON, default=list, nullable=False)
    consent_status = Column(String(50), default="verified", nullable=False)
    # ready | not_cloned (legacy fake engine / sandbox test voice) | provider_missing (deleted on provider)
    status = Column(String(50), default="ready", nullable=False)
    avatar_url = Column(Text, nullable=True)
    description = Column(Text, nullable=True)
    # Measured voice-accuracy reports keyed by language: {"en": {...}, "te": {...}} (see voice_eval.py)
    accuracy_report = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="voice_profiles")
    consents = relationship("VoiceConsent", back_populates="voice_profile", cascade="all, delete-orphan")
    audio_generations = relationship("AudioGeneration", back_populates="voice_profile", cascade="all, delete-orphan")
    video_projects = relationship("VideoProject", back_populates="voice_profile")

    @property
    def is_genuine_clone(self) -> bool:
        """True only for a voice actually cloned by a real provider from the user's recording."""
        return (self.provider or "").lower() in ("omnivoice", "elevenlabs") and bool(self.provider_voice_id)

    @property
    def is_test_voice(self) -> bool:
        return (self.provider or "").lower() in ("sandbox", "mock")

    @property
    def has_source_audio(self) -> bool:
        from backend.app.services.supabase_storage import ensure_local
        return bool(self.source_audio_path) and ensure_local(self.source_audio_path)


class VoiceConsent(Base):
    __tablename__ = "voice_consents"

    id = Column(GUID, primary_key=True, default=generate_uuid)
    user_id = Column(GUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    voice_profile_id = Column(GUID, ForeignKey("voice_profiles.id", ondelete="CASCADE"), nullable=True)
    consent_type = Column(String(100), default="owner_declaration", nullable=False)
    declaration_text = Column(Text, nullable=False)
    verification_phrase = Column(Text, nullable=True)
    verification_status = Column(String(50), default="verified", nullable=False)
    consent_timestamp = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="consents")
    voice_profile = relationship("VoiceProfile", back_populates="consents")

