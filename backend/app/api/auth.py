from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.config import settings
from backend.app.models.user import User, UsageCredits
from backend.app.schemas.auth import (
    UserRegister, UserLogin, UserResponse, Token, PasswordResetRequest, UserUpdate
)
from backend.app.utils.security import (
    verify_password, get_password_hash, create_access_token, get_current_user
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(user_in: UserRegister, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == user_in.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email already exists."
        )

    new_user = User(
        email=user_in.email.lower(),
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name or user_in.email.split("@")[0].capitalize(),
        is_active=True,
        is_verified=True
    )
    db.add(new_user)
    db.flush()

    # Initialize credits
    credits = UsageCredits(
        user_id=new_user.id,
        available_credits=5000,
        used_credits=0,
        tier="pro"
    )
    db.add(credits)
    db.commit()
    db.refresh(new_user)

    token = create_access_token({"sub": new_user.id})
    user_resp = UserResponse(
        id=new_user.id,
        email=new_user.email,
        full_name=new_user.full_name,
        is_active=new_user.is_active,
        is_verified=new_user.is_verified,
        created_at=new_user.created_at,
        available_credits=credits.available_credits,
        is_admin=bool(new_user.is_admin)
    )
    return Token(access_token=token, token_type="bearer", user=user_resp)


@router.post("/login", response_model=Token)
def login(user_in: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == user_in.email.lower()).first()
    if not user or not verify_password(user_in.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account is disabled.")

    token = create_access_token({"sub": user.id})
    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
    available_credits = credits.available_credits if credits else 5000

    user_resp = UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        created_at=user.created_at,
        available_credits=available_credits,
        is_admin=bool(user.is_admin)
    )
    return Token(access_token=token, token_type="bearer", user=user_resp)


@router.post("/forgot-password")
def forgot_password(req: PasswordResetRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.lower()).first()
    # Always return success message for security to prevent user enumeration
    return {"message": "Password reset by email is not configured on this server. Ask the administrator to reset it."}


def _profile(user: User, db: Session) -> UserResponse:
    credits = db.query(UsageCredits).filter(UsageCredits.user_id == user.id).first()
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        created_at=user.created_at,
        available_credits=credits.available_credits if credits else 5000,
        is_admin=bool(user.is_admin),
    )


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _profile(user, db)


@router.put("/me", response_model=UserResponse)
def update_current_user_profile(update: UserUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Change your own display name, email or password. Email/password changes need the current password."""
    changing_login = bool(update.new_password) or (update.email and update.email.lower() != user.email)
    if changing_login and not (update.current_password and verify_password(update.current_password, user.hashed_password)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter your current password to change your email or password.")
    if update.email and update.email.lower() != user.email:
        if db.query(User).filter(User.email == update.email.lower()).first():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A user with this email already exists.")
        user.email = update.email.lower()
    if update.full_name is not None:
        user.full_name = update.full_name.strip() or user.full_name
    if update.new_password:
        user.hashed_password = get_password_hash(update.new_password)
    db.commit()
    db.refresh(user)
    return _profile(user, db)
