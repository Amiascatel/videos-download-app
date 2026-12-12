import hashlib
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import httpx
from celery import shared_task

from app.config import get_settings
from app.database import SessionLocal
from app.models.media import MediaMetadata
from app.models.processing import FileRecord, ProcessingHistory, ProcessingJob
from app.integrations.youtube import YouTubeIntegration, YouTubeAccessError, classify_youtube_error
from app.integrations.youtube_session import decrypt_session
from app.models.user import User
from app.services.storage_service import StorageService
from app.services.platform_detector import detect_platform
from app.services.url_validator import UnsafeUrlError, validate_public_url
from app.services.video_converter import MediaProcessingError, VideoConverter
from app.services.media_filename import safe_download_filename, safe_storage_filename

settings = get_settings()


def _process_local_media(job_id: str, source_path: Path, output_format: str, quality: str, title: str | None = None) -> dict:
    db = SessionLocal()
    output_path: Path | None = None
    try:
        job = db.get(ProcessingJob, job_id)
        if job is None:
            raise MediaProcessingError("The processing job was not found.")

        upload_directory = (Path(settings.storage_dir) / "uploads").resolve()
        source_path = source_path.resolve()
        if source_path.parent != upload_directory or not source_path.is_file():
            raise MediaProcessingError("The uploaded source file is unavailable.")

        job.status = "processing"
        job.progress = 0
        job.progress_stage = "finalizing"
        job.started_at = datetime.now(timezone.utc)
        db.add(ProcessingHistory(job_id=job.id, from_status="pending", to_status="processing", message="Conversion started"))
        db.commit()

        output_path = Path(settings.storage_dir).resolve() / safe_storage_filename(title or source_path.stem, output_format, job_id)
        result = VideoConverter(settings.max_processing_seconds).convert(
            source_path,
            output_path,
            output_format,
            quality,
            progress_callback=lambda _detail: None,
        )

        storage = StorageService(settings.storage_dir)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        file_record = FileRecord(
            job_id=job.id,
            object_key=str(output_path),
            storage_backend="local",
            mime_type=(
                f"audio/{output_format}"
                if output_format in {"mp3", "wav", "aac", "flac"}
                else f"video/{output_format}"
            ),
            download_filename=safe_download_filename(title or source_path.stem, output_format),
            size_bytes=result["size_bytes"],
            sha256=storage.sha256(output_path),
            expires_at=expires_at,
        )
        db.add(file_record)
        job.status = "completed"
        job.progress = 100
        job.progress_stage = "download_ready"
        job.actual_size_bytes = result["size_bytes"]
        job.completed_at = datetime.now(timezone.utc)
        job.expires_at = expires_at
        db.add(ProcessingHistory(job_id=job.id, from_status="processing", to_status="completed", message="Conversion completed"))
        db.commit()
        return {"job_id": job_id, "status": "completed", "size_bytes": result["size_bytes"]}
    except (MediaProcessingError, OSError) as exc:
        job = db.get(ProcessingJob, job_id)
        if job is not None:
            previous_status = job.status
            job.status = "failed"
            job.progress_stage = "failed"
            job.error_code = "processing_failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.add(ProcessingHistory(job_id=job.id, from_status=previous_status, to_status="failed", message=str(exc)))
            db.commit()
        if output_path is not None:
            output_path.unlink(missing_ok=True)
        return {"job_id": job_id, "status": "failed", "error": str(exc)}
    finally:
        source_path = Path(source_path)
        if source_path.parent == (Path(settings.storage_dir) / "uploads").resolve():
            source_path.unlink(missing_ok=True)
        db.close()


@shared_task(bind=True, name="app.workers.tasks.process_uploaded_media_job")
def process_uploaded_media_job(self, job_id: str, source_path: str, output_format: str, quality: str, title: str | None = None) -> dict:
    return _process_local_media(job_id, Path(source_path), output_format, quality, title)


@shared_task(bind=True, max_retries=3)
def process_download_job(
    self,
    job_id: str,
    source_url: str,
    output_format: str,
    quality: str,
    user_id: str | None = None,
    source_format_id: str | None = None,
    audio_format_id: str | None = None,
    title: str | None = None,
    session_required: bool = False,
) -> dict:
    db = SessionLocal()
    source_path: Path | None = None
    output_path: Path | None = None
    try:
        job = db.get(ProcessingJob, job_id)
        if job is None:
            return {"error": "job_not_found"}

        job.status = "processing"
        job.progress = 0
        job.progress_stage = "preparing_download"
        job.downloaded_bytes = 0
        job.total_bytes = None
        job.download_speed_bps = None
        job.eta_seconds = None
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        last_progress_commit = 0.0

        def persist_download_progress(downloaded=None, total=None, speed=None, eta=None, stage="downloading", clear_total=False):
            nonlocal last_progress_commit
            now = time.monotonic()
            stage_changed = job.progress_stage != stage
            if not stage_changed and now - last_progress_commit < 0.75:
                return
            job.progress_stage = stage
            if downloaded is not None:
                job.downloaded_bytes = max(0, int(downloaded))
            if total is not None or clear_total:
                job.total_bytes = int(total) if total else None
            if isinstance(speed, (int, float)):
                job.download_speed_bps = float(speed)
            if isinstance(eta, (int, float)):
                job.eta_seconds = int(eta)
            if stage in {"merging_audio_video", "finalizing"}:
                job.download_speed_bps = None
                job.eta_seconds = None
            if total and total > 0:
                job.progress = min(100, int(min(downloaded, total) / total * 100))
            db.commit()
            last_progress_commit = now

        completed_transfer_bytes = 0

        def yt_dlp_progress(data):
            nonlocal completed_transfer_bytes
            status_name = data.get("status")
            if status_name == "finished":
                completed_transfer_bytes += int(data.get("downloaded_bytes") or 0)
                persist_download_progress(
                    completed_transfer_bytes,
                    completed_transfer_bytes,
                    data.get("speed"),
                    data.get("eta"),
                    "merging_audio_video",
                )
            elif status_name == "downloading":
                persist_download_progress(
                    completed_transfer_bytes + int(data.get("downloaded_bytes") or 0),
                    completed_transfer_bytes + int(data.get("total_bytes") or data.get("total_bytes_estimate") or 0) or None,
                    data.get("speed"),
                    data.get("eta"),
                    "downloading",
                    clear_total=True,
                )

        def yt_dlp_postprocessor(data):
            if data.get("status") in {"started", "processing"}:
                persist_download_progress(stage="merging_audio_video")

        validate_public_url(source_url)
        storage = StorageService(settings.storage_dir)
        source_path = storage.base_dir / f"{job_id}-source"
        if not title and job.media_metadata_id:
            metadata = db.get(MediaMetadata, job.media_metadata_id)
            title = metadata.title if metadata else None
        output_filename = safe_download_filename(title, output_format)
        output_path = storage.base_dir / safe_storage_filename(title, output_format, job_id)
        if detect_platform(source_url).integration_key == "youtube":
            owner = db.get(User, UUID(user_id)) if user_id else None

            def download_youtube_source(cookie_export):
                return YouTubeIntegration.download(
                    source_url,
                    str(storage.base_dir / f"{job_id}-source.%(ext)s"),
                    settings.max_upload_bytes,
                    cookie_export=cookie_export,
                    video_format_id=source_format_id,
                    audio_format_id=audio_format_id,
                    output_format=output_format if output_format in {"mp4", "webm", "mkv"} else "mp4",
                    progress_hook=yt_dlp_progress,
                    postprocessor_hook=yt_dlp_postprocessor,
                )

            try:
                cookie_export = (
                    decrypt_session(owner.youtube_session_encrypted)
                    if session_required and owner and owner.youtube_session_encrypted
                    else None
                )
                source_path = download_youtube_source(cookie_export)
            except Exception as exc:
                error_code, error_message = classify_youtube_error(exc)
                can_retry_with_session = (
                    not session_required
                    and owner is not None
                    and owner.youtube_session_encrypted is not None
                    and error_code in {"sign_in_required", "verification_required", "age_restricted", "private_video"}
                )
                if can_retry_with_session:
                    try:
                        source_path = download_youtube_source(decrypt_session(owner.youtube_session_encrypted))
                    except Exception as retry_exc:
                        error_code, error_message = classify_youtube_error(retry_exc)
                        logging.getLogger(__name__).warning(
                            "yt-dlp authenticated download failed job_id=%s code=%s exception=%s",
                            job_id,
                            error_code,
                            type(retry_exc).__name__,
                        )
                        raise YouTubeAccessError(error_code, error_message) from retry_exc
                else:
                    logging.getLogger(__name__).warning(
                        "yt-dlp download failed job_id=%s code=%s exception=%s",
                        job_id,
                        error_code,
                        type(exc).__name__,
                    )
                    raise YouTubeAccessError(error_code, error_message) from exc
            if source_path.stat().st_size > settings.max_upload_bytes:
                raise MediaProcessingError("The source exceeds the allowed file size.")
            job.progress = 100
            job.progress_stage = "finalizing"
            db.commit()
        else:
            current_url = source_url
            for _ in range(5):
                validate_public_url(current_url)
                with httpx.Client(timeout=30, follow_redirects=False) as client:
                    with client.stream("GET", current_url) as response:
                        if response.is_redirect:
                            location = response.headers.get("location")
                            if not location:
                                raise UnsafeUrlError("The source redirect was missing a location.")
                            current_url = str(httpx.URL(current_url).join(location))
                            continue
                        if not response.is_success:
                            raise MediaProcessingError(f"The source returned HTTP status {response.status_code}.")
                        mime = (response.headers.get("content-type") or "").split(";", 1)[0]
                        if not mime.startswith(("video/", "audio/")):
                            raise MediaProcessingError("The source did not return supported media.")

                        expected_size = int(response.headers["content-length"]) if response.headers.get("content-length", "").isdigit() else None
                        downloaded = 0
                        started = time.monotonic()
                        last_update = started
                        with source_path.open("wb") as file:
                            for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                                downloaded += len(chunk)
                                if downloaded > settings.max_upload_bytes:
                                    raise MediaProcessingError("The source exceeds the allowed file size.")
                                file.write(chunk)
                                now = time.monotonic()
                                if now - last_update >= 0.75 or (expected_size and downloaded >= expected_size):
                                    elapsed = max(0.001, now - started)
                                    persist_download_progress(
                                        downloaded,
                                        expected_size,
                                        downloaded / elapsed,
                                        (expected_size - downloaded) / (downloaded / elapsed) if expected_size and downloaded else None,
                                        clear_total=True,
                                    )
                                    db.commit()
                                    last_update = now
                        elapsed = max(0.001, time.monotonic() - started)
                        persist_download_progress(
                            downloaded,
                            expected_size,
                            downloaded / elapsed,
                            (expected_size - downloaded) / (downloaded / elapsed) if expected_size and downloaded else None,
                            clear_total=True,
                        )
                break
            else:
                raise MediaProcessingError("The source exceeded the allowed redirect limit.")

        if not source_path.is_file():
            raise MediaProcessingError("The authorized source could not be downloaded.")

        if job.total_bytes:
            job.progress = 100
        job.progress_stage = "finalizing"
        db.commit()

        if output_format in {"mp4", "webm", "mkv", "mp3", "wav", "aac", "flac"}:
            if source_path.suffix.lower() == f".{output_format}":
                source_path.replace(output_path)
                result = {"size_bytes": output_path.stat().st_size}
            else:
                job.progress = 0
                job.progress_stage = "converting"
                db.commit()
                result = VideoConverter(settings.max_processing_seconds).convert(
                    source_path,
                    output_path,
                    output_format,
                    quality,
                    job.duration_seconds,
                    lambda detail: _update_conversion_progress(db, job, detail),
                    preserve_quality=True,
                )
        else:
            raise MediaProcessingError("The requested format is not allowed.")

        sha256 = storage.sha256(output_path)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        file_record = FileRecord(
            job_id=job.id,
            object_key=str(output_path),
            storage_backend="local",
            mime_type=f"audio/{output_format}" if output_format in {"mp3", "wav", "aac", "flac"} else f"video/{output_format}",
            download_filename=output_filename,
            size_bytes=result["size_bytes"],
            sha256=sha256,
            expires_at=expires_at,
        )
        db.add(file_record)
        job.status = "completed"
        job.progress = 100
        job.progress_stage = "download_ready"
        job.actual_size_bytes = result["size_bytes"]
        job.completed_at = datetime.now(timezone.utc)
        job.expires_at = expires_at
        db.add(ProcessingHistory(job_id=job.id, from_status="processing", to_status="completed", message="Processing completed"))
        db.commit()
        source_path.unlink(missing_ok=True)
        return {"job_id": job_id, "status": "completed", "size_bytes": result["size_bytes"]}
    except httpx.HTTPError as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=2 ** self.request.retries)
        return _fail_download_job(db, job_id, str(exc))
    except YouTubeAccessError as exc:
        return _fail_download_job(db, job_id, str(exc), exc.code)
    except (UnsafeUrlError, MediaProcessingError, OSError) as exc:
        return _fail_download_job(db, job_id, str(exc))
    finally:
        if source_path is not None:
            source_path.unlink(missing_ok=True)
        for partial in (Path(settings.storage_dir).resolve()).glob(f"{job_id}-source*"):
            partial.unlink(missing_ok=True)
        if output_path is not None:
            job = db.get(ProcessingJob, job_id)
            if job is None or job.status != "completed":
                output_path.unlink(missing_ok=True)
        db.close()


def _update_conversion_progress(db, job, detail: dict) -> None:
    duration = detail.get("duration_seconds")
    out_time = detail.get("out_time_seconds")
    if duration and isinstance(out_time, (int, float)):
        job.progress = max(0, min(100, int(out_time / duration * 100)))
    job.progress_stage = "converting"
    db.commit()


def _fail_download_job(db, job_id: str, message: str, error_code: str = "processing_failed") -> dict:
    job = db.get(ProcessingJob, job_id)
    if job is not None:
        previous_status = job.status
        job.status = "failed"
        job.progress_stage = "failed"
        job.error_code = error_code
        job.error_message = message
        job.completed_at = datetime.now(timezone.utc)
        db.add(ProcessingHistory(
            job_id=job.id,
            from_status=previous_status,
            to_status="failed",
            message=message,
        ))
        db.commit()
    return {"job_id": job_id, "status": "failed", "error": message}
