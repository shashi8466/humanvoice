import os
import logging
from datetime import datetime
from typing import List, Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.user import User, UsageCredits
from backend.app.models.voice import VoiceProfile, VoiceConsent
from backend.app.schemas.voice import (
    VoiceResponse, VoiceUpdate, ShortSampleCheckResponse, EvaluateVoiceRequest, ListeningVerdict
)
from backend.app.utils.security import get_current_user
from backend.app.services.storage_service import StorageService
from backend.app.services.audio_service import AudioService
from backend.app.services.voice_providers.factory import (
    get_voice_provider, GENUINE_CLONE_PROVIDERS, sandbox_allowed,
)
from backend.app.services.voice_providers.elevenlabs import SUPPORTED_LANGUAGES
from backend.app.services.voice_synthesis import (
    synthesize_with_profile, provider_error_to_http, is_genuine_clone, STATUS_READY,
)
from backend.app.config import settings

logger = logging.getLogger("voiceverse.voices")
router = APIRouter(prefix="/voices", tags=["Voices"])


@router.get("/meta/languages")
def get_languages():
    return SUPPORTED_LANGUAGES


@router.post("/upload")
async def upload_voice_audio(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user)
):
    """
    Method A: Upload audio file (MP3, WAV, M4A, OGG).
    Validates duration, quality, converts to MP3.
    """
    allowed_exts = {".mp3", ".wav", ".m4a", ".ogg", ".oga", ".opus", ".aac", ".flac", ".webm", ".aif", ".aiff", ".wma"}
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format '{ext}'. Allowed formats: MP3, WAV, M4A, OGG, FLAC."
        )

    saved_path, rel_url = await StorageService.save_upload_file(file, "voices", "raw_", max_bytes=settings.MAX_AUDIO_UPLOAD_SIZE_MB * 1024 * 1024)
    
    # Standardize to MP3
    mp3_path = os.path.splitext(saved_path)[0] + "_std.wav"  # lossless enrollment copy
    try:
        AudioService.convert_to_wav(saved_path, mp3_path)
    except Exception as e:
        StorageService.delete_file(saved_path)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Audio processing error: {str(e)}")

    enrollment = AudioService.analyze_audio_enrollment(mp3_path)

    # Clean raw uploaded file
    StorageService.delete_file(saved_path)

    std_rel_url = f"/api/media/voices/{os.path.basename(mp3_path)}"
    return {
        "file_path": mp3_path,
        "audio_url": std_rel_url,
        "duration": enrollment["duration_seconds"],
        "speech_detected": enrollment["speech_detected"],
        "quality_rating": enrollment["quality_rating"],
        "noise_level": enrollment["noise_level"],
        "snr_db": enrollment["snr_db"],
        "clipping_percentage": enrollment["clipping_percentage"],
        "tier": enrollment["tier"],
        "recommendations": enrollment["recommendations"]
    }


@router.post("/record")
async def record_voice_audio(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user)
):
    """
    Method B: Upload direct browser recording (WebM / WAV).
    """
    saved_path, rel_url = await StorageService.save_upload_file(file, "voices", "rec_", max_bytes=settings.MAX_AUDIO_UPLOAD_SIZE_MB * 1024 * 1024)
    mp3_path = os.path.splitext(saved_path)[0] + "_std.wav"  # lossless enrollment copy
    try:
        AudioService.convert_to_wav(saved_path, mp3_path)
    except Exception as e:
        StorageService.delete_file(saved_path)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Recording processing error: {str(e)}")

    enrollment = AudioService.analyze_audio_enrollment(mp3_path)
    StorageService.delete_file(saved_path)

    std_rel_url = f"/api/media/voices/{os.path.basename(mp3_path)}"
    return {
        "file_path": mp3_path,
        "audio_url": std_rel_url,
        "duration": enrollment["duration_seconds"],
        "speech_detected": enrollment["speech_detected"],
        "quality_rating": enrollment["quality_rating"],
        "noise_level": enrollment["noise_level"],
        "snr_db": enrollment["snr_db"],
        "clipping_percentage": enrollment["clipping_percentage"],
        "tier": enrollment["tier"],
        "recommendations": enrollment["recommendations"]
    }


@router.post("/check-short-sample", response_model=ShortSampleCheckResponse)
async def check_short_sample(
    file: UploadFile = File(...),
    provider: str = Form("default"),
    user: User = Depends(get_current_user)
):
    if provider in ("", "default"):
        provider = settings.DEFAULT_VOICE_PROVIDER
    """
    Method C: Upload very short audio sample (including 1-2s) and check provider capability.
    Accurately diagnoses duration, speech presence, noise, and minimum provider requirements.
    """
    saved_path, rel_url = await StorageService.save_upload_file(file, "voices", "sample_", max_bytes=settings.MAX_AUDIO_UPLOAD_SIZE_MB * 1024 * 1024)
    try:
        validation = AudioService.validate_sample_for_cloning(saved_path, provider_name=provider)
        return ShortSampleCheckResponse(
            duration_seconds=validation["duration_seconds"],
            speech_detected=validation["speech_detected"],
            quality_score=validation["quality_score"],
            quality_rating=validation["quality_rating"],
            noise_level=validation["noise_level"],
            provider_name=validation["provider_name"],
            provider_minimum_seconds=validation["provider_minimum_seconds"],
            supported_for_instant_cloning=validation["supported_for_instant_cloning"],
            can_proceed=validation["can_proceed"],
            message=validation["message"],
            recommendation=validation["recommendation"]
        )
    finally:
        StorageService.delete_file(saved_path)


def _resolve_enrollment_path(audio_file_path: str) -> str:
    """
    The client sends back the path returned by /upload or /record. Only accept files inside the
    voices storage directory so a user cannot clone arbitrary server files or other users' audio.
    """
    voices_dir = os.path.realpath(os.path.join(settings.STORAGE_DIR, "voices"))
    real = os.path.realpath(audio_file_path or "")
    if os.path.commonpath([voices_dir, real]) != voices_dir or not os.path.isfile(real):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio recording file was not found on server. Please upload or record again."
        )
    return real


def _validate_enrollment_or_raise(audio_path: str, provider) -> None:
    """Server-side gate: never send silence / too-short audio to the provider and call it a clone."""
    try:
        enrollment = AudioService.analyze_audio_enrollment(audio_path)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid audio file: {e}")
    check = provider.validate_audio_sample(
        duration_seconds=enrollment["duration_seconds"],
        speech_detected=enrollment["speech_detected"],
        snr_rating=enrollment["snr_rating"],
    )
    if not check["can_proceed"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{check['message']} {check['recommendation']}".strip()
        )
    if enrollment["noise_level"] == "High" and provider.name != "sandbox":
        logger.info("Enrollment audio is noisy (snr=%s dB); cloning anyway", enrollment.get("snr_db"))


def _get_cloning_provider(provider_name: Optional[str]):
    try:
        name = (provider_name or settings.DEFAULT_VOICE_PROVIDER).lower()
        provider = get_voice_provider(settings.DEFAULT_VOICE_PROVIDER.lower() if name == "default" else name)
    except Exception as e:
        raise provider_error_to_http(e, "Voice cloning unavailable")
    if provider.name not in GENUINE_CLONE_PROVIDERS and not (provider.name == "sandbox" and sandbox_allowed()):
        raise HTTPException(status_code=400, detail=f"Provider '{provider.name}' cannot clone voices.")
    return provider


@router.post("/clone", response_model=VoiceResponse)
async def clone_voice_profile(
    voice_name: str = Form(...),
    description: Optional[str] = Form(None),
    audio_file_path: str = Form(...),
    provider_name: Optional[str] = Form(None),
    consent_type: str = Form("owner_declaration"),
    declaration_text: str = Form(...),
    verification_phrase: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Genuine voice cloning:
    1. Consent declaration validated
    2. Enrollment audio path restricted to this server's voice storage and validated (speech, duration)
    3. The actual recording is submitted to ElevenLabs Instant Voice Cloning
    4. The returned voice ID is verified to exist on the provider
    5. Only then is the profile saved (status 'ready'); any failure returns an error and saves nothing
    """
    if not declaration_text or len(declaration_text.strip()) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mandatory voice ownership consent declaration must be acknowledged."
        )
    voice_name = (voice_name or "").strip()
    if not voice_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voice name is required.")

    audio_file_path = _resolve_enrollment_path(audio_file_path)

    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
    if not credits or credits.available_credits < 100:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Insufficient credits. Voice profile cloning requires 100 credits."
        )

    provider = _get_cloning_provider(provider_name)
    _validate_enrollment_or_raise(audio_file_path, provider)

    try:
        provider_voice_id = await provider.create_voice(
            name=voice_name,
            audio_file_path=audio_file_path,
            description=description,
            labels={"app": "voiceverse", "user": user.id[:8]}
        )
    except Exception as e:
        logger.warning("Clone failed for user=%s provider=%s: %s", user.id, provider.name, e)
        raise provider_error_to_http(e, "Voice cloning failed")

    logger.info("Clone OK user=%s provider=%s provider_voice_id=%s", user.id, provider.name, provider_voice_id)
    supported_codes = [lang["code"] for lang in SUPPORTED_LANGUAGES]

    avatar_color = f"https://api.dicebear.com/7.x/bottts/svg?seed={voice_name}"
    profile = VoiceProfile(
        user_id=user.id,
        voice_name=voice_name,
        provider=provider.name,
        provider_voice_id=provider_voice_id,
        source_audio_path=audio_file_path,
        supported_languages=supported_codes,
        consent_status="verified",
        status=STATUS_READY,
        avatar_url=avatar_color,
        description=description
    )
    db.add(profile)
    db.flush()

    # Save Consent Record
    consent = VoiceConsent(
        user_id=user.id,
        voice_profile_id=profile.id,
        consent_type=consent_type,
        declaration_text=declaration_text,
        verification_phrase=verification_phrase,
        verification_status="verified"
    )
    db.add(consent)

    # Deduct credits
    credits.available_credits -= 100
    credits.used_credits += 100
    db.commit()
    db.refresh(profile)

    return profile


@router.post("/{voice_id}/sync", response_model=VoiceResponse)
async def sync_voice_to_elevenlabs(
    voice_id: str,
    target_provider: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Re-clones an existing profile (legacy 'free_neural', sandbox test voice, or a voice deleted on the
    provider) from its stored original recording with a genuine cloning provider. The profile ID is kept,
    so TTS history and video projects continue to reference it.
    """
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id, VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")

    if not voice.source_audio_path or not os.path.exists(voice.source_audio_path):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Source audio recording is missing or was deleted. Please re-enroll with a new recording."
        )

    provider = _get_cloning_provider(target_provider)
    _validate_enrollment_or_raise(voice.source_audio_path, provider)

    try:
        new_voice_id = await provider.create_voice(
            name=voice.voice_name,
            audio_file_path=voice.source_audio_path,
            description=voice.description,
            labels={"app": "voiceverse", "user": user.id[:8]}
        )
    except Exception as e:
        logger.warning("Re-clone failed profile=%s: %s", voice.id, e)
        raise provider_error_to_http(e, "Voice cloning failed")

    old_provider, old_id = voice.provider, voice.provider_voice_id
    old_was_genuine = is_genuine_clone(voice)
    voice.provider = provider.name
    voice.provider_voice_id = new_voice_id
    voice.status = STATUS_READY
    db.commit()
    db.refresh(voice)
    logger.info("Re-clone OK profile=%s %s:%s -> %s:%s", voice.id, old_provider, old_id, provider.name, new_voice_id)
    # Remove the superseded clone so it doesn't linger on the provider.
    if old_was_genuine and old_id and old_id != new_voice_id:
        try:
            await get_voice_provider(old_provider).delete_voice(old_id)
        except Exception as e:
            logger.warning("Could not delete superseded voice %s:%s: %s", old_provider, old_id, e)
    return voice


@router.get("", response_model=List[VoiceResponse])
def list_voices(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """
    Returns user's saved voice profiles.
    """
    voices = db.query(VoiceProfile).filter(VoiceProfile.user_id == user.id).order_by(VoiceProfile.created_at.desc()).all()
    return voices


@router.get("/{voice_id}", response_model=VoiceResponse)
def get_voice(voice_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id, VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")
    return voice


@router.patch("/{voice_id}", response_model=VoiceResponse)
def update_voice(
    voice_id: str,
    update_in: VoiceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id, VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")

    if update_in.voice_name:
        voice.voice_name = update_in.voice_name
    if update_in.description is not None:
        voice.description = update_in.description
    if update_in.avatar_url:
        voice.avatar_url = update_in.avatar_url

    db.commit()
    db.refresh(voice)
    return voice


@router.delete("/{voice_id}")
async def delete_voice(
    voice_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id, VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")

    # Delete the clone on the provider too (only genuine clones exist there).
    if is_genuine_clone(voice):
        try:
            provider = get_voice_provider(voice.provider)
            await provider.delete_voice(voice.provider_voice_id)
        except Exception as e:
            logger.warning("Could not delete provider voice %s: %s", voice.provider_voice_id, e)

    # Delete source audio file
    if voice.source_audio_path:
        StorageService.delete_file(voice.source_audio_path)

    db.delete(voice)
    db.commit()
    return {"message": "Voice profile successfully deleted."}


# Test sentences for accuracy checks: different words from the enrollment and the preview, so the
# check measures whether NEW text still sounds like the speaker.
EVAL_SENTENCES = {
    "en": "Yesterday evening I walked to the market, bought some fresh vegetables, and talked with an old friend about our plans for the weekend.",
    "te": "నిన్న సాయంత్రం నేను మార్కెట్‌కి వెళ్లి కొన్ని తాజా కూరగాయలు కొన్నాను, ఒక పాత స్నేహితుడితో వారాంతపు ప్రణాళికల గురించి మాట్లాడాను.",
    "hi": "कल शाम मैं बाज़ार गया, कुछ ताज़ी सब्ज़ियाँ खरीदीं, और एक पुराने दोस्त से सप्ताहांत की योजनाओं के बारे में बात की।",
}


def _media_url(path: Optional[str]) -> Optional[str]:
    from backend.app.services.supabase_storage import ensure_local
    if not path or not ensure_local(path):
        return None
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(settings.STORAGE_DIR)).replace("\\", "/")
    return None if rel.startswith("..") else f"/api/media/{rel}"


@router.post("/{voice_id}/evaluate")
async def evaluate_voice_accuracy(
    voice_id: str,
    req: EvaluateVoiceRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Voice accuracy check: generates a NEW sentence with this profile's saved voice (same path as
    Preview/TTS/Video), then measures it against a held-out stretch of the user's original recording:
    speaker-embedding similarity, pitch, intonation, timbre, pace and pronunciation. Returns the
    measurements plus both audio clips so the user can also judge by ear.
    """
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id, VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")
    if not voice.source_audio_path or not os.path.exists(voice.source_audio_path):
        raise HTTPException(status_code=400, detail="The original recording is missing, so there is nothing to compare against.")

    language = req.language if req.language in EVAL_SENTENCES or req.text else "en"
    text = (req.text or EVAL_SENTENCES[language]).strip()
    audio_bytes, model_id = await synthesize_with_profile(voice, text, language, purpose="evaluation", db=db)
    gen_path, _ = StorageService.save_bytes(audio_bytes, "audio", ".mp3", f"eval_{voice.id[:8]}_{language}_")

    import uuid as _uuid
    report_id = _uuid.uuid4().hex
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(900.0, connect=10.0)) as client:
            r = await client.post(f"{settings.VOICE_ENGINE_URL.rstrip('/')}/evaluate", json={
                "source_audio_path": os.path.abspath(voice.source_audio_path),
                "generated_audio_path": os.path.abspath(gen_path),
                "text": text, "language": language, "report_id": report_id,
                "voice_id": voice.provider_voice_id if voice.provider == "omnivoice" else None,
            })
    except httpx.TransportError:
        raise HTTPException(status_code=503, detail="The local voice engine (which runs the accuracy check) is not running. Start start_voice_engine.bat.")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Voice accuracy check failed: {r.text[:300]}")

    report = r.json()
    report["original_clip_url"] = _media_url(report.pop("original_clip_path", None))
    report["generated_audio_url"] = _media_url(report.pop("generated_audio_path", None))
    report.update({"provider": voice.provider, "provider_voice_id": voice.provider_voice_id,
                   "model_id": model_id, "created_at": datetime.utcnow().isoformat() + "Z"})

    reports = dict(voice.accuracy_report or {})
    old = reports.get(language) or {}
    for key in ("generated_audio_url", "original_clip_url"):
        old_url = old.get(key)
        if old_url:
            StorageService.delete_file(os.path.join(settings.STORAGE_DIR, old_url.replace("/api/media/", "")))
    reports[language] = report
    voice.accuracy_report = reports
    db.commit()
    logger.info("Accuracy check profile=%s lang=%s overall=%s sim=%s", voice.id, language, report["overall"],
                report["checks"]["speaker_similarity"]["value"])
    return report


@router.post("/{voice_id}/listening")
def record_listening_verdict(
    voice_id: str,
    req: ListeningVerdict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Stores the user's own listening judgement next to the measured report."""
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id, VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")
    reports = dict(voice.accuracy_report or {})
    if req.language not in reports:
        raise HTTPException(status_code=400, detail="Run the voice accuracy check for this language first.")
    entry = dict(reports[req.language])
    entry["listening"] = {"sounds_like_me": req.sounds_like_me, "note": req.note,
                          "at": datetime.utcnow().isoformat() + "Z"}
    reports[req.language] = entry
    voice.accuracy_report = reports
    db.commit()
    return entry


PREVIEW_SENTENCES = {
    "en": "Hello! This is a preview of my cloned voice. Every word you hear is generated fresh from my own voice.",
    "te": "నమస్కారం! ఇది నా క్లోన్ చేయబడిన స్వరం యొక్క ప్రివ్యూ. మీరు వింటున్న ప్రతి పదం నా స్వంత స్వరం నుండి రూపొందించబడింది.",
    "hi": "नमस्ते! यह मेरी क्लोन की गई आवाज़ का प्रीव्यू है। आप जो भी शब्द सुन रहे हैं, वह मेरी अपनी आवाज़ से बनाया गया है।",
}


@router.post("/{voice_id}/preview")
async def preview_voice(
    voice_id: str,
    language: str = "en",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Generates a fresh short sentence with this profile's saved provider voice ID through the same
    synthesis path as TTS and video. Never plays stored sample/demo audio or a default voice.
    """
    voice = db.query(VoiceProfile).filter(VoiceProfile.id == voice_id, VoiceProfile.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found.")

    language = language if language in PREVIEW_SENTENCES else "en"
    audio_bytes, model_id = await synthesize_with_profile(
        voice, PREVIEW_SENTENCES[language], language, purpose="preview", db=db
    )
    path, rel_url = StorageService.save_bytes(audio_bytes, "audio", ".mp3", f"prev_{voice.id[:8]}_")
    return {
        "preview_url": rel_url,
        "provider": voice.provider,
        "provider_voice_id": voice.provider_voice_id,
        "model_id": model_id,
        "language": language,
    }
