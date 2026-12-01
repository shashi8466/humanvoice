import os
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.user import User, UsageCredits
from backend.app.models.voice import VoiceProfile
from backend.app.models.audio import AudioGeneration
from backend.app.schemas.tts import TTSGenerateRequest, TTSResponse
from backend.app.utils.security import get_current_user
from backend.app.services.storage_service import StorageService
from backend.app.services.audio_service import AudioService
from backend.app.services.voice_synthesis import synthesize_with_profile

router = APIRouter(prefix="/tts", tags=["Text-to-Speech"])


@router.post("/generate", response_model=TTSResponse)
async def generate_speech(
    req: TTSGenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    Multilingual TTS Generation using saved cloned voice profile.
    One saved voice profile -> Multiple languages (Telugu, English, Hindi, etc.)
    """
    # 1. Fetch & authorize voice profile
    voice = db.query(VoiceProfile).filter(
        VoiceProfile.id == req.voice_profile_id,
        VoiceProfile.user_id == user.id
    ).first()

    if not voice:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected voice profile not found or does not belong to you."
        )

    # 2. Check credits
    char_count = len(req.input_text.strip())
    required_credits = max(5, int(char_count / 10))

    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
    if not credits or credits.available_credits < required_credits:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Insufficient credits ({credits.available_credits if credits else 0} available, {required_credits} required)."
        )

    # 3. Synthesize with the profile's saved provider voice ID (shared path with Preview & Video)
    settings_dict = req.settings.model_dump() if req.settings else {}
    audio_bytes, model_id = await synthesize_with_profile(
        voice, req.input_text, req.language, settings=settings_dict, purpose="tts", db=db
    )
    settings_dict["model_id"] = model_id
    settings_dict["provider_voice_id"] = voice.provider_voice_id

    # 4. Save generated audio file
    prefix = f"tts_{req.language}_"
    saved_path, rel_url = StorageService.save_bytes(audio_bytes, "audio", ".mp3", prefix)
    info = AudioService.get_audio_info(saved_path)

    # 5. Persist AudioGeneration record
    generation = AudioGeneration(
        user_id=user.id,
        voice_profile_id=voice.id,
        title=req.title or f"{voice.voice_name} - {req.language.upper()}",
        input_text=req.input_text,
        language=req.language,
        audio_path=saved_path,
        audio_format="mp3",
        duration=info["duration"],
        file_size_bytes=info["file_size"],
        settings=settings_dict,
        status="completed"
    )
    db.add(generation)

    # 6. Deduct credits
    credits.available_credits -= required_credits
    credits.used_credits += required_credits
    db.commit()
    db.refresh(generation)

    return TTSResponse(
        id=generation.id,
        voice_profile_id=voice.id,
        voice_name=voice.voice_name,
        title=generation.title,
        input_text=generation.input_text,
        language=generation.language,
        audio_url=rel_url,
        audio_format="mp3",
        duration=generation.duration,
        file_size_bytes=generation.file_size_bytes,
        status=generation.status,
        created_at=generation.created_at,
        model_id=model_id
    )


@router.get("/history", response_model=List[TTSResponse])
def get_tts_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    generations = db.query(AudioGeneration).filter(
        AudioGeneration.user_id == user.id
    ).order_by(AudioGeneration.created_at.desc()).all()

    results = []
    for g in generations:
        voice_name = g.voice_profile.voice_name if g.voice_profile else "Deleted Voice"
        filename = os.path.basename(g.audio_path)
        audio_url = f"/api/media/audio/{filename}"
        results.append(TTSResponse(
            id=g.id,
            voice_profile_id=g.voice_profile_id,
            voice_name=voice_name,
            title=g.title,
            input_text=g.input_text,
            language=g.language,
            audio_url=audio_url,
            audio_format=g.audio_format,
            duration=g.duration,
            file_size_bytes=g.file_size_bytes,
            status=g.status,
            created_at=g.created_at
        ))
    return results


@router.get("/{generation_id}", response_model=TTSResponse)
def get_tts_item(generation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g = db.query(AudioGeneration).filter(
        AudioGeneration.id == generation_id,
        AudioGeneration.user_id == user.id
    ).first()
    if not g:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generation item not found.")

    voice_name = g.voice_profile.voice_name if g.voice_profile else "Deleted Voice"
    filename = os.path.basename(g.audio_path)
    audio_url = f"/api/media/audio/{filename}"

    return TTSResponse(
        id=g.id,
        voice_profile_id=g.voice_profile_id,
        voice_name=voice_name,
        title=g.title,
        input_text=g.input_text,
        language=g.language,
        audio_url=audio_url,
        audio_format=g.audio_format,
        duration=g.duration,
        file_size_bytes=g.file_size_bytes,
        status=g.status,
        created_at=g.created_at
    )


@router.delete("/{generation_id}")
def delete_tts_item(generation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    g = db.query(AudioGeneration).filter(
        AudioGeneration.id == generation_id,
        AudioGeneration.user_id == user.id
    ).first()
    if not g:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generation item not found.")

    StorageService.delete_file(g.audio_path)
    db.delete(g)
    db.commit()
    return {"message": "Audio generation record deleted successfully."}

