from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.user import User, UsageCredits
from backend.app.models.voice import VoiceProfile
from backend.app.models.audio import AudioGeneration
from backend.app.models.video import VideoProject
from backend.app.schemas.credits import CreditsResponse
from backend.app.utils.security import get_current_user

router = APIRouter(prefix="", tags=["Credits & Usage"])


@router.get("/credits", response_model=CreditsResponse)
def get_user_credits(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
    if not credits:
        credits = UsageCredits(user_id=user.id, available_credits=5000, used_credits=0, tier="pro")
        db.add(credits)
        db.commit()
        db.refresh(credits)

    return CreditsResponse(
        available_credits=credits.available_credits,
        used_credits=credits.used_credits,
        total_credits=credits.available_credits + credits.used_credits,
        tier=credits.tier,
        updated_at=credits.updated_at
    )


@router.get("/usage")
def get_usage_metrics(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    voices_count = db.query(VoiceProfile).filter(VoiceProfile.user_id == user.id).count()
    audio_count = db.query(AudioGeneration).filter(AudioGeneration.user_id == user.id).count()
    video_count = db.query(VideoProject).filter(VideoProject.user_id == user.id).count()
    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()

    return {
        "voices_count": voices_count,
        "audio_generations_count": audio_count,
        "video_projects_count": video_count,
        "available_credits": credits.available_credits if credits else 0,
        "used_credits": credits.used_credits if credits else 0,
        "tier": credits.tier if credits else "free"
    }

