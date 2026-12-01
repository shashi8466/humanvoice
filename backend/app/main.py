import os
import logging
from fastapi import FastAPI

# Diagnostic logs (voice IDs, model IDs, chunk counts). API keys and audio content are never logged.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs full URLs at INFO
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from backend.app.config import settings
from backend.app.database import init_db
from backend.app.api import auth, voices, tts, video, credits, jobs, settings as settings_api

# Initialize Database Schema & Default Seeds
init_db()

# Recover from interrupted work and remove stale temporary files (safe locations only)
from backend.app.database import SessionLocal as _SessionLocal
from backend.app.services.maintenance import (
    recover_interrupted_jobs, cleanup_temp_files, cleanup_superseded_videos, acquire_primary_lock,
)
if acquire_primary_lock():
    recover_interrupted_jobs(_SessionLocal)
    cleanup_temp_files()
    cleanup_superseded_videos(_SessionLocal)
else:
    logging.getLogger("voiceverse.maintenance").warning(
        "Another VoiceVerse backend is already running; skipping startup recovery so its jobs are not disturbed.")

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Multilingual AI Voice Cloning and Video Voiceover Studio API",
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

from backend.app.config import STARTUP_ERRORS

if STARTUP_ERRORS:
    # Misconfigured deployment (e.g. SECRET_KEY missing on Vercel): say so on every request - the app's
    # own error handling shows this text - rather than serving with a broken configuration.
    from fastapi import Request
    from fastapi.responses import JSONResponse
    logging.getLogger("voiceverse.config").error("Refusing to serve: %s", " | ".join(STARTUP_ERRORS))

    @app.middleware("http")
    async def _refuse_when_misconfigured(request: Request, call_next):
        return JSONResponse(status_code=503, content={"detail": "The backend is not configured: " + " ".join(STARTUP_ERRORS)})

# CORS Setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows browser access across development ports
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Static Storage for Media Streaming & Downloads
storage_abs_dir = os.path.abspath(settings.STORAGE_DIR)
os.makedirs(storage_abs_dir, exist_ok=True)
app.mount(f"{settings.API_V1_STR}/media", StaticFiles(directory=storage_abs_dir), name="media")

# Include API Routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(voices.router, prefix=settings.API_V1_STR)
app.include_router(tts.router, prefix=settings.API_V1_STR)
app.include_router(video.router, prefix=settings.API_V1_STR)
app.include_router(credits.router, prefix=settings.API_V1_STR)
app.include_router(jobs.router, prefix=settings.API_V1_STR)
app.include_router(settings_api.router, prefix=settings.API_V1_STR)


@app.get(f"{settings.API_V1_STR}/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "provider": settings.DEFAULT_VOICE_PROVIDER,
        "voice_engine_url": settings.VOICE_ENGINE_URL if settings.DEFAULT_VOICE_PROVIDER == "omnivoice" else None,
        "elevenlabs_configured": bool(settings.ELEVENLABS_API_KEY)
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000)
