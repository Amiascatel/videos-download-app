import pytest

from app.services.upload_validation import validate_media_header


def test_accepts_mp4_file_signature():
    assert validate_media_header("clip.mp4", b"\x00\x00\x00\x18ftypisom") == ".mp4"


def test_accepts_wav_file_signature():
    assert validate_media_header("voice.wav", b"RIFF\x24\x00\x00\x00WAVE") == ".wav"


def test_rejects_mismatched_extension_and_content():
    with pytest.raises(ValueError, match="does not match"):
        validate_media_header("clip.mp4", b"ID3\x04\x00\x00")


def test_rejects_unsupported_extensions():
    with pytest.raises(ValueError, match="extension is not supported"):
        validate_media_header("script.exe", b"MZ")
