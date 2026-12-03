import os
from typing import List, Union
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator


class Settings(BaseSettings):
    PROJECT_NAME: str = "VoiceVerse AI"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api"

    # AI Voice Provider - both genuinely clone the speaker from the user's recording:
    #   'omnivoice'  - free, local OmniVoice engine (voice_engine/server.py). Weights are non-commercial.
    #   'elevenlabs' - paid cloud API (Starter plan or higher for Instant Voice Cloning).
    # 'sandbox' (synthetic tones) is only usable when ALLOW_SANDBOX_PROVIDER=true (automated tests).
    DEFAULT_VOICE_PROVIDER: str = "omnivoice"
    VOICE_ENGINE_URL: str = "http://127.0.0.1:8100"
    OMNIVOICE_NUM_STEP: int = 0  # 0 = engine default; higher = better quality, slower on CPU
    ALLOW_SANDBOX_PROVIDER: bool = False
    # Secrets come from backend/.env - never hardcode them here.
    ELEVENLABS_API_KEY: str = ""
    # eleven_v4 supports Telugu, Hindi, English (+90 languages) with clone speaker preservation.
    # eleven_multilingual_v2 does NOT support Telugu.
    ELEVENLABS_MODEL_ID: str = "eleven_v4"

    # Database
    DATABASE_URL: str = "sqlite:///./voice_studio.db"

    # Supabase (remote sync / database / auth / storage)
    SUPABASE_URL: str = ""
    SUPABASE_PROJECT_ID: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "voiceverse-media"
    # Mirror audio/video/voice files to the Supabase Storage bucket (needs the two values above).
    SUPABASE_STORAGE_ENABLED: bool = True

    # Security
    # JWT signing key. Set a long random value in backend/.env (never commit it). If it is missing a random
    # one is generated at startup (see below), so logins simply expire when the server restarts.
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # First administrator. Created on first start ONLY when no admin exists yet; afterwards the admin changes
    # the email/password in Settings and these values are ignored. Keep them in backend/.env (never commit).
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""
    ADMIN_NAME: str = "Administrator"

    # Storage & Upload limits
    STORAGE_DIR: str = "./storage"
    MAX_AUDIO_UPLOAD_SIZE_MB: int = 50
    MAX_VIDEO_UPLOAD_SIZE_MB: int = 200

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173"
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            if isinstance(v, str):
                import json
                try:
                    return json.loads(v)
                except Exception:
                    return [v]
            return v
        return ["*"]

    class Config:
        # Resolve backend/.env regardless of the working directory the server is started from.
        env_file = (".env", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
        case_sensitive = True
        extra = "ignore"


settings = Settings()

# True when running on Vercel (the platform sets VERCEL=1). There the code directory is read-only, only the
# OS temp directory is writable (and it is per-instance and ephemeral), and many instances run at once.
ON_VERCEL = bool(os.environ.get("VERCEL"))

# Problems that make the app unusable. main.py answers every /api request with a clear 503 explaining them
# (instead of crashing at import, which on Vercel only shows an opaque "500 FUNCTION_INVOCATION_FAILED").
STARTUP_ERRORS: List[str] = []

if not settings.SECRET_KEY.strip():
    import secrets
    import logging
    settings.SECRET_KEY = secrets.token_urlsafe(48)
    if ON_VERCEL:
        # Every serverless instance would otherwise invent its own random key and reject tokens issued by
        # another instance, so logins would fail at random. Refuse to serve until it is configured.
        STARTUP_ERRORS.append(
            "SECRET_KEY is not set. Add it under Project Settings > Environment Variables in Vercel "
            "(a long random string, e.g. python -c \"import secrets; print(secrets.token_urlsafe(48))\"), "
            "enable it for Production, then redeploy.")
    else:
        logging.getLogger("voiceverse.config").warning(
            "SECRET_KEY is not set in backend/.env - using a random key for this run. Logins will expire when "
            "the server restarts. Set a permanent value (see backend/.env.example).")

if ON_VERCEL:
    import logging
    import tempfile
    _log = logging.getLogger("voiceverse.config")
    # "./storage" is inside the read-only deployment bundle; use the writable temp directory instead.
    if settings.STORAGE_DIR in ("./storage", "storage"):
        settings.STORAGE_DIR = os.path.join(tempfile.gettempdir(), "voiceverse_storage")
    if settings.DATABASE_URL.startswith("sqlite"):
        # SQLite on Vercel lives in per-instance temp storage: an account created on one instance does not
        # exist on the next, so sign-up works and the following login fails with 401. Refuse instead.
        STARTUP_ERRORS.append(
            "DATABASE_URL is not set. Sign-up and login need a real hosted database: add your Supabase "
            "Postgres connection string as DATABASE_URL in Vercel (Supabase > Project Settings > Database > "
            "Connection string > Transaction pooler), then redeploy.")
        settings.DATABASE_URL = "sqlite:///" + os.path.join(tempfile.gettempdir(), "voice_studio.db").replace("\\", "/")

# Hosted providers hand out "postgres://..." which SQLAlchemy 2 no longer accepts.
if settings.DATABASE_URL.startswith("postgres://"):
    settings.DATABASE_URL = "postgresql://" + settings.DATABASE_URL[len("postgres://"):]
# Newer SQLAlchemy defaults a bare "postgresql://" to the psycopg3 driver; this project ships psycopg2.
if settings.DATABASE_URL.startswith("postgresql://"):
    settings.DATABASE_URL = "postgresql+psycopg2://" + settings.DATABASE_URL[len("postgresql://"):]

# Ensure storage directories exist
os.makedirs(os.path.join(settings.STORAGE_DIR, "audio"), exist_ok=True)
os.makedirs(os.path.join(settings.STORAGE_DIR, "video"), exist_ok=True)
os.makedirs(os.path.join(settings.STORAGE_DIR, "voices"), exist_ok=True)
os.makedirs(os.path.join(settings.STORAGE_DIR, "temp"), exist_ok=True)

