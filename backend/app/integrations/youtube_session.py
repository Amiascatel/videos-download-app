import time

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


class YouTubeSessionError(ValueError):
    pass


def _fernet() -> Fernet:
    key = get_settings().youtube_session_encryption_key
    if not key:
        raise YouTubeSessionError(
            "Authorized YouTube sessions are disabled until YOUTUBE_SESSION_ENCRYPTION_KEY is configured."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise YouTubeSessionError("YOUTUBE_SESSION_ENCRYPTION_KEY is invalid.") from exc


def validate_cookie_export(contents: bytes) -> str:
    if not contents or len(contents) > 256 * 1024:
        raise YouTubeSessionError("The cookie export must be between 1 byte and 256 KiB.")
    try:
        text = contents.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise YouTubeSessionError("The cookie export must be a UTF-8 Netscape cookie file.") from exc
    lines = text.splitlines()
    if not lines or lines[0].strip() not in {"# Netscape HTTP Cookie File", "# HTTP Cookie File"}:
        raise YouTubeSessionError("Upload a Netscape-format cookie export from your own browser session.")

    allowed_domains = {
        "youtube.com", ".youtube.com", "www.youtube.com", "m.youtube.com",
        "google.com", ".google.com", "accounts.google.com", ".accounts.google.com",
        "googleusercontent.com", ".googleusercontent.com",
    }
    valid_cookie = False
    for line in lines[1:]:
        if not line or line.startswith("#") and not line.startswith("#HttpOnly_"):
            continue
        fields = line.removeprefix("#HttpOnly_").split("\t")
        if len(fields) != 7:
            raise YouTubeSessionError("The cookie export contains an invalid Netscape cookie row.")
        domain = fields[0].lower()
        if domain not in allowed_domains:
            raise YouTubeSessionError("Only YouTube and Google cookies are accepted.")
        try:
            expires_at = int(fields[4])
        except ValueError as exc:
            raise YouTubeSessionError("The cookie export contains an invalid expiration value.") from exc
        if fields[5] and fields[6] and (expires_at == 0 or expires_at > int(time.time())):
            valid_cookie = True
    if not valid_cookie:
        raise YouTubeSessionError("The cookie export contains no unexpired YouTube or Google cookies. Export your current session again.")
    return text


def encrypt_session(contents: str) -> str:
    return _fernet().encrypt(contents.encode("utf-8")).decode("ascii")


def decrypt_session(encrypted: str) -> str:
    try:
        return _fernet().decrypt(encrypted.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as exc:
        raise YouTubeSessionError("The stored YouTube session cannot be decrypted; reconnect it.") from exc
