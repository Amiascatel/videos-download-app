from datetime import datetime, timedelta, timezone
import logging
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User

settings = get_settings()
password_hasher = PasswordHasher()
bearer_scheme = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_access_token(user_id: UUID) -> str:
    secret = getattr(settings, "jwt_secret", "change-this-development-secret")
    expire = datetime.now(timezone.utc) + timedelta(minutes=60)
    return jwt.encode(
        {"sub": str(user_id), "exp": expire},
        secret,
        algorithm="HS256",
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"code": "authentication_required", "message": "Authentication is required."})
    secret = getattr(settings, "jwt_secret", "change-this-development-secret")
    try:
        payload = jwt.decode(credentials.credentials, secret, algorithms=["HS256"])
        user_id = UUID(payload["sub"])
    except (JWTError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"code": "invalid_token", "message": "The access token is invalid."}) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail={"code": "invalid_user", "message": "The user is unavailable."})
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None:
        return None
    secret = getattr(settings, "jwt_secret", "change-this-development-secret")
    try:
        payload = jwt.decode(credentials.credentials, secret, algorithms=["HS256"])
        user_id = UUID(payload["sub"])
    except (JWTError, KeyError, ValueError, TypeError):
        # Media analysis, uploads, and job creation are public endpoints. An
        # expired browser token must not turn those anonymous-capable requests
        # into authentication failures. Protected endpoints still use
        # get_current_user and reject the same credential.
        logger.info("optional_auth_rejected reason=invalid_or_expired_token")
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        logger.info("optional_auth_rejected reason=user_unavailable")
        return None
    return user
