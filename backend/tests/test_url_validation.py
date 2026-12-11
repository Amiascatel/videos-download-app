import pytest

from app.services.platform_detector import detect_platform
from app.services.url_validator import UnsafeUrlError, validate_public_url


def test_detects_youtube():
    platform = detect_platform("https://www.youtube.com/watch?v=example")
    assert platform.name == "YouTube"
    assert not platform.is_direct_url


def test_detects_direct_url():
    platform = detect_platform("https://example.com/authorized.mp4")
    assert platform.name == "Direct URL"
    assert platform.is_direct_url


def test_rejects_loopback_url():
    with pytest.raises(UnsafeUrlError):
        validate_public_url("http://127.0.0.1/video.mp4")


def test_rejects_credentials():
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://user:password@example.com/video.mp4")
