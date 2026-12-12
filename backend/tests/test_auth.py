from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt

from app.models.user import User
from app.security.auth import (
    create_access_token,
    get_current_user,
    get_optional_user,
    hash_password,
    settings,
    verify_password,
)


def test_password_round_trip():
    hashed = hash_password("a-long-secure-test-password")
    assert hashed != "a-long-secure-test-password"
    assert verify_password("a-long-secure-test-password", hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_is_not_empty():
    token = create_access_token(uuid4())
    assert isinstance(token, str)
    assert len(token) > 30


class FakeUserDb:
    def __init__(self, user):
        self.user = user

    def get(self, _model, _user_id):
        return self.user


def credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def test_optional_auth_accepts_valid_token():
    user_id = uuid4()
    user = User(id=user_id, is_active=True)
    token = create_access_token(user_id)

    assert get_optional_user(credentials(token), FakeUserDb(user)) is user


@pytest.mark.parametrize("token", [
    jwt.encode(
        {"sub": str(uuid4()), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm="HS256",
    ),
    "not-a-jwt",
])
def test_optional_auth_treats_expired_or_invalid_token_as_anonymous(token):
    assert get_optional_user(credentials(token), FakeUserDb(None)) is None


def test_optional_auth_accepts_missing_token():
    assert get_optional_user(None, FakeUserDb(None)) is None


@pytest.mark.parametrize("token", [
    jwt.encode(
        {"sub": str(uuid4()), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm="HS256",
    ),
    "not-a-jwt",
])
def test_protected_auth_rejects_expired_or_invalid_token(token):
    with pytest.raises(HTTPException) as error:
        get_current_user(credentials(token), FakeUserDb(None))

    assert error.value.status_code == 401
    assert error.value.detail["code"] == "invalid_token"


def test_protected_auth_rejects_missing_token():
    with pytest.raises(HTTPException) as error:
        get_current_user(None, FakeUserDb(None))

    assert error.value.status_code == 401
    assert error.value.detail["code"] == "authentication_required"
