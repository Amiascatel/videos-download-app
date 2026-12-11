from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User, UserPreferences
from app.schemas.users import (
    LoginRequest,
    PreferencesUpdate,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.security.auth import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if db.query(User).filter(User.email == email).first() is not None:
        raise HTTPException(status_code=409, detail={"code": "email_exists", "message": "An account already uses this email."})
    user = User(
        email=email,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        role="user",
    )
    db.add(user)
    db.flush()
    db.add(UserPreferences(user_id=user.id, preferences_json={}))
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == str(payload.email).lower()).first()
    if user is None or user.password_hash is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail={"code": "invalid_credentials", "message": "Email or password is incorrect."})
    if not user.is_active:
        raise HTTPException(status_code=403, detail={"code": "account_disabled", "message": "This account is disabled."})
    return TokenResponse(access_token=create_access_token(user.id))


users_router = APIRouter(prefix="/users", tags=["Users"])


@users_router.get("/me", response_model=UserResponse)
def get_profile(user: User = Depends(get_current_user)):
    return UserResponse(id=str(user.id), email=user.email, display_name=user.display_name, role=user.role)


@users_router.patch("/me/preferences")
def update_preferences(payload: PreferencesUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    preferences = db.get(UserPreferences, user.id)
    if preferences is None:
        preferences = UserPreferences(user_id=user.id, preferences_json={})
        db.add(preferences)
    preferences.default_format = payload.default_format
    preferences.default_quality = payload.default_quality
    db.commit()
    return {
        "default_format": preferences.default_format,
        "default_quality": preferences.default_quality,
    }
