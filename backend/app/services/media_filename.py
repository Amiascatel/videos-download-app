import re
import unicodedata


_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_INVALID_EXTENSION = re.compile(r"[^a-z0-9]")
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


def safe_download_filename(title: str | None, output_format: str | None) -> str:
    """Build a safe, browser-facing filename from untrusted media metadata."""
    extension = (output_format or "bin").lower().lstrip(".")
    extension = _INVALID_EXTENSION.sub("", extension)[:10] or "bin"

    stem = unicodedata.normalize("NFKC", title or "")
    stem = _INVALID_FILENAME_CHARS.sub("_", stem)
    stem = " ".join(stem.split()).strip(" .")[:180].rstrip(" .")
    if stem.lower().endswith(f".{extension}"):
        stem = stem[: -(len(extension) + 1)].rstrip(" .")
    if not stem or stem in {".", ".."}:
        stem = "media"
    if stem.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES:
        stem = f"_{stem}"
    return f"{stem}.{extension}"


def safe_storage_filename(title: str | None, output_format: str | None, unique_id: str) -> str:
    """Keep storage outputs collision-safe while retaining a recognizable title."""
    filename = safe_download_filename(title, output_format)
    stem, extension = filename.rsplit(".", 1)
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", unique_id)[:80] or "job"
    return f"{stem}-{safe_id}.{extension}"
