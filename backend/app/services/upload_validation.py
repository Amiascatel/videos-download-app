from pathlib import Path


ALLOWED_UPLOAD_EXTENSIONS = {
    ".aac",
    ".flac",
    ".m4a",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp3",
    ".mp4",
    ".ogg",
    ".wav",
    ".webm",
}


def validate_media_header(filename: str, header: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError("This media file extension is not supported.")

    is_iso_bmff = len(header) >= 12 and header[4:8] == b"ftyp"
    is_matroska = header.startswith(b"\x1a\x45\xdf\xa3")
    is_mp3 = header.startswith(b"ID3") or (
        len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0
    )
    is_aac = len(header) >= 2 and header[0] == 0xFF and header[1] & 0xF6 == 0xF0

    signatures = {
        ".aac": is_aac,
        ".flac": header.startswith(b"fLaC"),
        ".m4a": is_iso_bmff,
        ".m4v": is_iso_bmff,
        ".mkv": is_matroska,
        ".mov": is_iso_bmff,
        ".mp3": is_mp3,
        ".mp4": is_iso_bmff,
        ".ogg": header.startswith(b"OggS"),
        ".wav": len(header) >= 12 and header.startswith(b"RIFF") and header[8:12] == b"WAVE",
        ".webm": is_matroska,
    }

    if not signatures[extension]:
        raise ValueError("The uploaded file content does not match a supported media format.")
    return extension
