import uuid
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Float, BigInteger, JSON
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.db_types import GUID


def generate_uuid():
    return str(uuid.uuid4())


class AudioGeneration(Base):
    __tablename__ = "audio_generations"

    id = Column(GUID, primary_key=True, default=generate_uuid)
    user_id = Column(GUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    voice_profile_id = Column(GUID, ForeignKey("voice_profiles.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), default="Generated Voiceover")
    input_text = Column(Text, nullable=False)
    language = Column(String(10), nullable=False)  # 'te', 'en', 'hi', etc.
    audio_path = Column(Text, nullable=False)
    audio_format = Column(String(10), default="mp3")
    duration = Column(Float, default=0.0)
    file_size_bytes = Column(BigInteger, default=0)
    settings = Column(JSON, default=dict)
    status = Column(String(50), default="completed")  # queued, processing, completed, failed
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="audio_generations")
    voice_profile = relationship("VoiceProfile", back_populates="audio_generations")

