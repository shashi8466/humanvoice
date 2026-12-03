import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.db_types import GUID


def generate_uuid():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(GUID, primary_key=True, default=generate_uuid)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False, nullable=False, server_default='0')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    voice_profiles = relationship("VoiceProfile", back_populates="user", cascade="all, delete-orphan")
    consents = relationship("VoiceConsent", back_populates="user", cascade="all, delete-orphan")
    audio_generations = relationship("AudioGeneration", back_populates="user", cascade="all, delete-orphan")
    video_projects = relationship("VideoProject", back_populates="user", cascade="all, delete-orphan")
    credits = relationship("UsageCredits", back_populates="user", uselist=False, cascade="all, delete-orphan")
    jobs = relationship("GenerationJob", back_populates="user", cascade="all, delete-orphan")


class UsageCredits(Base):
    __tablename__ = "usage_credits"

    id = Column(GUID, primary_key=True, default=generate_uuid)
    user_id = Column(GUID, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    available_credits = Column(Integer, default=5000, nullable=False)
    used_credits = Column(Integer, default=0, nullable=False)
    tier = Column(String(50), default="pro", nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="credits")

