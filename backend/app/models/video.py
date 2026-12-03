import uuid
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Float, Integer, JSON
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.db_types import GUID


def generate_uuid():
    return str(uuid.uuid4())


class VideoProject(Base):
    __tablename__ = "video_projects"

    id = Column(GUID, primary_key=True, default=generate_uuid)
    user_id = Column(GUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    voice_profile_id = Column(GUID, ForeignKey("voice_profiles.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), default="Untitled Video Project")
    mode = Column(String(50), default="dubbing")  # 'replace_voice' or 'dubbing'
    original_video_path = Column(Text, nullable=False)
    original_audio_path = Column(Text, nullable=True)
    source_language = Column(String(10), default="auto")
    target_language = Column(String(10), default="te")
    transcript = Column(JSON, default=list)  # [{'start': 0.0, 'end': 3.5, 'text': '...'}]
    translated_transcript = Column(JSON, default=list)  # [{'start': 0.0, 'end': 3.5, 'text': '...'}]
    final_video_path = Column(Text, nullable=True)
    # The generated cloned-voice track (narration or composite dub), kept separately so the video
    # can be re-exported with any mix of original audio / narration without regenerating speech.
    narration_audio_path = Column(Text, nullable=True)
    # Background music/effects of the original audio with the speech removed (Demucs), cached.
    music_audio_path = Column(Text, nullable=True)
    # What the narration contains and how it was verified: script, actor voice, transcript check, mix.
    narration_meta = Column(JSON, nullable=True)
    # FFprobe details of the uploaded video: resolution, fps, codecs, audio info, container, size.
    media_info = Column(JSON, nullable=True)
    # Draft narration settings (script, actor voice, language, speed, timing) saved when generation
    # starts, so a project can be reopened and regenerated even if the last run failed.
    narration_draft = Column(JSON, nullable=True)
    processing_status = Column(String(50), default="pending")  # pending, processing, completed, failed
    progress_percent = Column(Integer, default=0)
    duration = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="video_projects")
    voice_profile = relationship("VoiceProfile", back_populates="video_projects")

