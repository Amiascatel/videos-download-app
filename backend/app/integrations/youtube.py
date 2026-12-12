import asyncio
import logging
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from yt_dlp import YoutubeDL

from app.integrations.youtube_session import YouTubeSessionError, validate_cookie_export

logger = logging.getLogger(__name__)


YOUTUBE_OEMBED_ENDPOINT = "https://www.youtube.com/oembed"
SUPPORTED_SOURCE_CONTAINERS = {
    "3gp", "aac", "flac", "m4a", "m4v", "mkv", "mov", "mp3", "mp4",
    "ogg", "opus", "ts", "wav", "webm",
}


class YouTubeAccessError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _YtDlpLogger:
    def debug(self, _message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        code, _ = classify_youtube_error(message)
        logger.info("yt-dlp diagnostic platform=youtube level=warning code=%s", code)

    def error(self, message: str) -> None:
        code, _ = classify_youtube_error(message)
        logger.warning("yt-dlp diagnostic platform=youtube level=error code=%s", code)


def classify_youtube_error(error: BaseException) -> tuple[str, str]:
    text = str(error).lower().replace(chr(0x2019), "'").replace(chr(0x2018), "'")
    cases = (
        (("confirm your age", "age-restricted", "age restricted", "age verification required"), "age_restricted", "YouTube marks this video as age-restricted. Connect your own session only if your account is eligible to view it, or provide an authorized original file.",),
        (("sign in to confirm you're not a bot", "sign in to confirm you are not a bot", "confirm you're not a bot", "confirm you are not a bot"), "verification_required", "YouTube requested sign-in verification for this request. This does not establish an age or regional restriction. If you can play the video while signed in, you may connect your own session; MediaFlow cannot bypass the verification check.",),
        (("cookies are no longer valid", "cookies have expired", "cookie has expired", "invalid youtube session", "invalid authentication cookie", "stored youtube session cannot be decrypted"), "session_invalid", "The saved YouTube session appears expired or invalid. Reconnect your own session if you can view this video, or provide an authorized original file.",),
        (("login required", "sign in to view", "sign in to access", "requires authentication", "authentication required"), "sign_in_required", "YouTube requires an authorized account session for this video. Connect your own session if you can view it, or provide an authorized original file.",),
        (("private video", "video is private"), "private_video", "This video is private. Connect an account that is authorized to view it, or upload an original file you own.",),
        (("not available in your country", "not available in your region", "geo-restricted", "geographic restriction", "blocked in your country", "blocked in your region"), "geo_restricted", "This video is unavailable in this region. Account sign-in will not change the regional restriction; use an authorized source available in your region.",),
        (("too many requests", "http error 429", "status code 429", "rate limit"), "rate_limited", "YouTube temporarily rate-limited this request. Wait before retrying.",),
        (("unable to download webpage", "unable to download api page", "urlopen error", "name resolution", "network is unreachable", "connection reset", "connection timed out", "timed out"), "network_error", "MediaFlow could not reach YouTube to inspect this video. Check backend connectivity and retry; this does not indicate an account restriction.",),
        (("http error 403", "http error 401", "forbidden"), "request_denied", "YouTube denied this extraction request. The response does not identify an age or regional restriction; retry later or connect your own session only if you can view the video.",),
        (("video unavailable", "has been removed", "does not exist", "unavailable video"), "video_unavailable", "This video is unavailable or has been removed.",),
        (("requested format is not available", "format is not available", "no video formats found", "no playable formats"), "formats_unavailable", "YouTube did not provide a supported, downloadable format for this video.",),
        (("challenge solver", "javascript challenge", "js challenge", "nsig extraction failed", "signature extraction failed", "no supported javascript runtime"), "player_runtime_unavailable", "YouTube's player data could not be processed because the supported JavaScript runtime is unavailable. Retry after the backend runtime is installed; this is not an account restriction.",),
    )
    for markers, code, message in cases:
        if any(marker in text for marker in markers):
            return code, message
    return "extraction_failed", "YouTube did not provide formats for this video. You can upload an original file you own or try an authorized direct media source."


@contextmanager
def _session_cookiefile(cookie_export: str | None):
    if cookie_export is None:
        yield None
        return
    validated = validate_cookie_export(cookie_export.encode("utf-8"))
    with tempfile.TemporaryDirectory(prefix="mediaflow-youtube-") as directory:
        cookiefile = Path(directory) / "cookies.txt"
        cookiefile.write_text(validated, encoding="utf-8")
        cookiefile.chmod(0o600)
        yield str(cookiefile)


def get_video_id(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.hostname in {"youtu.be", "www.youtu.be"}:
        return parsed.path.strip("/").split("/", 1)[0] or None

    video_id = parse_qs(parsed.query).get("v", [None])[0]
    if video_id:
        return video_id

    path_parts = parsed.path.strip("/").split("/")
    if len(path_parts) == 2 and path_parts[0] in {"embed", "shorts", "live"}:
        return path_parts[1]
    return None


class YouTubeIntegration:
    async def inspect(self, url: str, cookie_export: str | None = None) -> dict:
        # Anonymous extraction is preferred. A user's session is retried only
        # when anonymous access returned no formats or an access-specific error.
        error_code: str | None = None
        availability_message: str | None = None
        try:
            extracted = await asyncio.to_thread(self._extract, url, False)
            result = self._analysis_result(url, extracted, session_required=False)
            if result["download_available"]:
                return result
            error_code = "formats_unavailable"
            availability_message = "YouTube returned no downloadable formats without an account session."
        except Exception as exc:
            error_code, availability_message = classify_youtube_error(exc)
            logger.warning("yt-dlp inspect failed platform=youtube code=%s exception=%s", error_code, type(exc).__name__)

        retry_with_session = error_code in {
            "formats_unavailable", "sign_in_required", "verification_required",
            "age_restricted", "private_video",
        }
        if cookie_export and retry_with_session:
            try:
                with _session_cookiefile(cookie_export) as cookiefile:
                    extracted = await asyncio.to_thread(self._extract, url, False, None, None, cookiefile)
                result = self._analysis_result(url, extracted, session_required=True)
                if result["download_available"]:
                    return result
                error_code = "formats_unavailable"
                availability_message = "The connected session did not expose a supported downloadable format."
            except YouTubeSessionError:
                error_code, availability_message = classify_youtube_error(
                    RuntimeError("The stored YouTube session cookie has expired or is invalid")
                )
                logger.warning("yt-dlp authenticated inspect failed platform=youtube code=%s", error_code)
            except Exception as exc:
                error_code, availability_message = classify_youtube_error(exc)
                logger.warning("yt-dlp authenticated inspect failed platform=youtube code=%s exception=%s", error_code, type(exc).__name__)

        return await self._oembed(url, availability_message, error_code)

    @classmethod
    def _analysis_result(cls, url: str, extracted: dict, session_required: bool) -> dict:
        formats = cls._public_formats(extracted)
        return {
            "accepted": True,
            "id": str(extracted.get("id") or get_video_id(url) or "youtube"),
            "title": extracted.get("title") or "YouTube video",
            "duration_seconds": extracted.get("duration"),
            "thumbnail_url": extracted.get("thumbnail"),
            "formats": formats,
            "download_available": bool(formats),
            "metadata_only": not bool(formats),
            "availability_message": None if formats else "YouTube did not provide downloadable formats for this video.",
            "availability_code": None if formats else "formats_unavailable",
            "session_required": session_required if formats else False,
        }

    @staticmethod
    def _extract(
        url: str,
        download: bool,
        output: str | None = None,
        max_filesize: int | None = None,
        cookiefile: str | None = None,
        format_selector: str | None = None,
        merge_output_format: str = "mp4",
        progress_hook=None,
        postprocessor_hook=None,
    ) -> dict:
        options = {
            "quiet": True,
            "logger": _YtDlpLogger(),
            "no_warnings": True,
            "noplaylist": True,
            "ignoreerrors": False,
            "socket_timeout": 20,
            "retries": 2,
            "fragment_retries": 2,
            "nocheckcertificate": False,
            "cookiefile": cookiefile,
            "cookiesfrombrowser": None,
            "allow_unplayable_formats": False,
            # Do not run third-party YouTube challenge solvers or fetch remote solver code.
            "remote_components": [],
            # Use yt-dlp's supported local Deno runtime when installed. Remote
            # solver downloads remain disabled; yt-dlp-ejs comes from the
            # pinned local Python dependency.
            "js_runtimes": {"deno": {}},
            # Keep yt-dlp's maintained default player-client set. Hard-coding
            # clients here makes extraction brittle as YouTube changes them.
            "extractor_args": {},
            "format": format_selector or "bestvideo*+bestaudio/best",
            "outtmpl": output or "%(id)s.%(ext)s",
            "merge_output_format": merge_output_format,
            "overwrites": True,
            "progress_hooks": [progress_hook] if progress_hook else [],
            "postprocessor_hooks": [postprocessor_hook] if postprocessor_hook else [],
        }
        if max_filesize is not None:
            options["max_filesize"] = max_filesize
        with YoutubeDL(options) as ydl:
            return ydl.extract_info(url, download=download)

    @staticmethod
    def _public_formats(info: dict) -> list[dict]:
        formats: dict[str, dict] = {}
        duration = info.get("duration")
        for item in info.get("formats") or []:
            if item.get("has_drm"):
                continue
            container = (item.get("ext") or "").lower()
            if container not in SUPPORTED_SOURCE_CONTAINERS:
                continue
            audio_only = item.get("vcodec") == "none" and item.get("acodec") not in {None, "none"}
            video_only = item.get("vcodec") not in {None, "none"}
            if not audio_only and not video_only:
                continue
            height = item.get("height")
            quality = f"{height}p" if isinstance(height, int) else (item.get("format_note") or None)
            format_id = str(item.get("format_id") or "")
            if not format_id or not re.fullmatch(r"[A-Za-z0-9_-]+", format_id):
                continue
            exact_size = item.get("filesize")
            approximate_size = item.get("filesize_approx")
            bitrate = item.get("tbr") or item.get("vbr") or item.get("abr")
            estimated_size = exact_size or approximate_size
            size_source = "exact" if exact_size else "approximate" if approximate_size else None
            if estimated_size is None and isinstance(bitrate, (int, float)) and isinstance(duration, (int, float)):
                estimated_size = int(bitrate * 1000 * duration / 8)
                size_source = "bitrate"
            formats[format_id] = {
                "id": format_id,
                "container": container,
                "quality": quality,
                "height": height if isinstance(height, int) else None,
                "fps": item.get("fps"),
                "video_codec": item.get("vcodec") if item.get("vcodec") != "none" else None,
                "audio_codec": item.get("acodec") if item.get("acodec") != "none" else None,
                "bitrate_kbps": bitrate,
                "size_bytes": exact_size,
                "filesize_approx": approximate_size,
                "estimated_size_bytes": estimated_size,
                "size_source": size_source,
                "has_video": video_only,
                "has_audio": item.get("acodec") not in {None, "none"},
                "mime_type": ("audio/" if audio_only else "video/") + container,
            }
        # Format IDs are yt-dlp's selectable stream identifiers. Retain distinct
        # FPS, codecs, and bitrate variants even at the same resolution.
        return list(formats.values())

    async def _oembed(self, url: str, availability_message: str | None = None, availability_code: str | None = None) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
                response = await client.get(
                    YOUTUBE_OEMBED_ENDPOINT,
                    params={"url": url, "format": "json"},
                )
        except httpx.TimeoutException:
            return {
                "accepted": False,
                "failure_status": 504,
                "failure_code": "metadata_timeout",
                "reason": "YouTube metadata lookup timed out.",
            }
        except httpx.HTTPError:
            return {
                "accepted": False,
                "failure_status": 502,
                "failure_code": "metadata_unreachable",
                "reason": "YouTube metadata could not be reached.",
            }

        if response.status_code == 404:
            return {
                "accepted": False,
                "failure_status": 422,
                "failure_code": "metadata_unavailable",
                "reason": "YouTube did not return metadata for this video. It may be private, removed, or unavailable for embedding.",
            }
        if not response.is_success:
            return {
                "accepted": False,
                "failure_status": 502,
                "failure_code": "metadata_http_error",
                "reason": f"YouTube metadata lookup returned HTTP status {response.status_code}.",
            }

        try:
            metadata = response.json()
        except ValueError:
            return {
                "accepted": False,
                "failure_status": 502,
                "failure_code": "metadata_invalid_response",
                "reason": "YouTube returned an invalid metadata response.",
            }

        title = metadata.get("title")
        if not isinstance(title, str) or not title.strip():
            return {
                "accepted": False,
                "failure_status": 502,
                "failure_code": "metadata_missing_title",
                "reason": "YouTube metadata did not include a title.",
            }

        thumbnail_url = metadata.get("thumbnail_url")
        return {
            "accepted": True,
            "id": get_video_id(url) or "youtube",
            "title": title,
            "thumbnail_url": thumbnail_url if isinstance(thumbnail_url, str) else None,
            "formats": [],
            "download_available": False,
            "metadata_only": True,
            "availability_message": availability_message,
            "availability_code": availability_code,
        }

    @classmethod
    def download(
        cls,
        url: str,
        output_template: str,
        max_filesize: int,
        cookie_export: str | None = None,
        video_format_id: str | None = None,
        audio_format_id: str | None = None,
        output_format: str = "mp4",
        progress_hook=None,
        postprocessor_hook=None,
    ) -> Path:
        """Download a non-DRM stream using public access or the requesting user's own session."""
        if video_format_id and not re.fullmatch(r"[A-Za-z0-9_-]+", video_format_id):
            raise ValueError("The selected video format is invalid.")
        if audio_format_id and not re.fullmatch(r"[A-Za-z0-9_-]+", audio_format_id):
            raise ValueError("The selected audio format is invalid.")
        format_selector = video_format_id or audio_format_id or "bestvideo*+bestaudio/best"
        if video_format_id and audio_format_id:
            format_selector = f"{video_format_id}+{audio_format_id}"
        with _session_cookiefile(cookie_export) as cookiefile:
            info = cls._extract(
                url,
                True,
                output_template,
                max_filesize,
                cookiefile,
                format_selector,
                output_format,
                progress_hook,
                postprocessor_hook,
            )
        requested = info.get("requested_downloads") or []
        filepath = info.get("filepath") or info.get("_filename")
        if not filepath and requested:
            filepath = requested[0].get("filepath")
        if not filepath:
            raise RuntimeError("yt-dlp completed without producing a media file.")
        path = Path(filepath)
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError("yt-dlp did not produce a media file.")
        return path
