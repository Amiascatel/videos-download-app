from app.security.auth import create_access_token, hash_password, verify_password


def test_password_round_trip():
    hashed = hash_password("a-long-secure-test-password")
    assert hashed != "a-long-secure-test-password"
    assert verify_password("a-long-secure-test-password", hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_is_not_empty():
    from uuid import uuid4
    token = create_access_token(uuid4())
    assert isinstance(token, str)
    assert len(token) > 30
