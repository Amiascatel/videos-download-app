import hashlib

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from uuid import UUID
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.media import MediaMetadata
from app.models.processing import ProcessingHistory, ProcessingJob
from app.schemas.jobs import DownloadJobCreate, DownloadJobResponse
from app.services.media_analyzer import analyze_media_url
from app.services.url_validator import UnsafeUrlError, validate_public_url
from app.workers.celery_app import celery_app
from app.integrations.youtube_session import decrypt_session, YouTubeSessionError
from app.security.auth import get_optional_user
from app.models.user import User

router = APIRouter(prefix="/downloads", tags=["Downloads"])


@router.get("/jobs", response_model=list[DownloadJobResponse])
def list_download_jobs(db: Session = Depends(get_db)):
    jobs = db.query(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(100).all()
    return [
        DownloadJobResponse(
            id=job.id,
            status=job.status,
            progress=job.progress,
            progress_stage=job.progress_stage,
            downloaded_bytes=job.downloaded_bytes,
            total_bytes=job.total_bytes,
            download_speed_bps=job.download_speed_bps,
            eta_seconds=job.eta_seconds,
            requested_format=job.requested_format,
            requested_quality=job.requested_quality,
            actual_size_bytes=job.actual_size_bytes,
            expires_at=job.expires_at.isoformat() if job.expires_at else None,
            error_code=job.error_code,
            error_message=job.error_message,
        )
        for job in jobs
    ]


@router.post("/jobs", response_model=DownloadJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_download_job(payload: DownloadJobCreate, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)):
    url = str(payload.url)
    try:
        validate_public_url(url)
        cookie_export = decrypt_session(user.youtube_session_encrypted) if user and user.youtube_session_encrypted else None
        analysis = await analyze_media_url(url, cookie_export=cookie_export)
    except UnsafeUrlError as exc:
        raise HTTPException(status_code=422, detail={"code": "unsafe_url", "message": str(exc)}) from exc
    except YouTubeSessionError as exc:
        raise HTTPException(status_code=503, detail={"code": "youtube_session_unavailable", "message": str(exc)}) from exc
    if not analysis["accepted"]:
        raise HTTPException(
            status_code=analysis.get("failure_status", 422),
            detail={"code": analysis.get("failure_code", "analysis_unavailable"), "message": analysis["reason"]},
        )
    if not analysis.get("download_available", False):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "download_unavailable",
                "message": "This source only provides a metadata preview; no downloadable formats are available.",
            },
        )
    available_formats = analysis.get("formats", [])
    selected_format = next(
        (item for item in available_formats if item.get("id") == payload.source_format_id),
        None,
    ) if payload.source_format_id else None
    if payload.source_format_id and selected_format is None:
        raise HTTPException(
            status_code=422,
            detail={"code": "format_unavailable", "message": "The selected source format is no longer available. Analyze the URL again."},
        )
    selected_audio = next(
        (item for item in available_formats if item.get("id") == payload.audio_format_id),
        None,
    ) if payload.audio_format_id else None
    video_formats = {"mp4", "webm", "mkv"}
    audio_formats = {"mp3", "wav", "aac", "flac"}
    if payload.audio_format_id and (
        selected_audio is None
        or not selected_audio.get("has_audio")
        or selected_audio.get("has_video")
        or selected_format is None
        or (payload.format in video_formats and not selected_format.get("has_video"))
        or (payload.format in video_formats and selected_format.get("has_audio"))
    ):
        raise HTTPException(
            status_code=422,
            detail={"code": "audio_format_unavailable", "message": "The selected audio stream is no longer available. Analyze the URL again."},
        )
    has_video_source = any(item.get("mime_type", "").startswith("video/") for item in available_formats)
    has_audio_source = any(item.get("mime_type", "").startswith("audio/") for item in available_formats)
    if payload.format in video_formats and (
        (selected_format is not None and not selected_format.get("has_video"))
        or (selected_format is None and has_audio_source and not has_video_source)
    ):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "format_unsupported",
                "message": "An audio-only source cannot be converted to a video format.",
            },
        )
    if payload.format not in video_formats | audio_formats:
        raise HTTPException(
            status_code=422,
            detail={"code": "format_unsupported", "message": "The requested output format is not supported."},
        )

    audio_format_id = payload.audio_format_id
    if selected_format and selected_format.get("has_video") and not selected_format.get("has_audio") and not audio_format_id:
        best_audio = max(
            (item for item in available_formats if item.get("has_audio") and not item.get("has_video")),
            key=lambda item: item.get("bitrate_kbps") or 0,
            default=None,
        )
        audio_format_id = best_audio.get("id") if best_audio else None
    selected_quality = selected_format.get("quality") if selected_format else payload.quality
    if selected_format and selected_format.get("fps"):
        selected_quality = f"{selected_quality or ''} {selected_format['fps']:g} fps".strip()
    task_source_format_id = payload.source_format_id
    task_audio_format_id = audio_format_id
    if payload.format in audio_formats and selected_format:
        audio_choice = selected_audio
        if audio_choice is None and selected_format.get("has_audio") and not selected_format.get("has_video"):
            audio_choice = selected_format
        if audio_choice is None:
            audio_choice = max(
                (item for item in available_formats if item.get("has_audio") and not item.get("has_video")),
                key=lambda item: item.get("bitrate_kbps") or 0,
                default=None,
            )
        if audio_choice:
            task_source_format_id = audio_choice["id"]
            task_audio_format_id = None
            selected_quality = (
                f"{round(audio_choice['bitrate_kbps'])} kb/s"
                if audio_choice.get("bitrate_kbps")
                else audio_choice.get("container")
            )

    source_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()
    media = db.query(MediaMetadata).filter(MediaMetadata.source_url_hash == source_hash).first()
    if media is None:
        media = MediaMetadata(
            source_url_hash=source_hash,
            platform=analysis["platform"],
            title=analysis["title"],
            metadata_json={"formats": analysis["formats"]},
        )
        db.add(media)
        db.flush()

    job = ProcessingJob(
        user_id=user.id if user else None,
        media_metadata_id=media.id,
        job_type="download",
        status="pending",
        progress=0,
        requested_format=payload.format,
        requested_quality=selected_quality,
        duration_seconds=analysis.get("duration_seconds"),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        task = celery_app.send_task(
            "app.workers.tasks.process_download_job",
            args=[
                str(job.id), url, payload.format, payload.quality,
                str(user.id) if user else None,
                task_source_format_id,
                task_audio_format_id,
                analysis.get("title"),
                bool(analysis.get("session_required")),
            ],
        )
        job.celery_task_id = task.id
    except Exception as exc:
        job.status = "failed"
        job.error_code = "queue_unavailable"
        job.error_message = "The background queue is unavailable."
        db.add(ProcessingHistory(job_id=job.id, from_status="pending", to_status="failed", message="Queue unavailable"))
        db.commit()
        raise HTTPException(status_code=503, detail={"code": "queue_unavailable", "message": "The background queue is unavailable."}) from exc

    db.commit()
    return DownloadJobResponse(
        id=job.id,
        status=job.status,
        progress=job.progress,
        progress_stage=job.progress_stage,
        downloaded_bytes=job.downloaded_bytes,
        total_bytes=job.total_bytes,
        download_speed_bps=job.download_speed_bps,
        eta_seconds=job.eta_seconds,
        requested_format=job.requested_format,
        requested_quality=job.requested_quality,
        actual_size_bytes=job.actual_size_bytes,
        expires_at=job.expires_at.isoformat() if job.expires_at else None,
        error_code=job.error_code,
        error_message=job.error_message,
    )


@router.get("/jobs/{job_id}", response_model=DownloadJobResponse)
def get_download_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail={"code": "job_not_found", "message": "Job not found."})
    return DownloadJobResponse(
        id=job.id,
        status=job.status,
        progress=job.progress,
        progress_stage=job.progress_stage,
        downloaded_bytes=job.downloaded_bytes,
        total_bytes=job.total_bytes,
        download_speed_bps=job.download_speed_bps,
        eta_seconds=job.eta_seconds,
        requested_format=job.requested_format,
        requested_quality=job.requested_quality,
        actual_size_bytes=job.actual_size_bytes,
        expires_at=job.expires_at.isoformat() if job.expires_at else None,
        error_code=job.error_code,
        error_message=job.error_message,
    )


@router.get("/jobs/{job_id}/download")
def deliver_download(job_id: str, db: Session = Depends(get_db)):
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail={"code": "job_not_found", "message": "Job not found."})
    if job.status != "completed":
        raise HTTPException(status_code=409, detail={"code": "job_not_ready", "message": "The job is not ready for download."})

    file_record = next(iter(job.files), None)
    if file_record is None:
        raise HTTPException(status_code=404, detail={"code": "file_not_found", "message": "Output file not found."})
    if file_record.deleted_at is not None:
        raise HTTPException(status_code=410, detail={"code": "file_expired", "message": "The download has expired."})

    from datetime import datetime, timezone
    if file_record.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail={"code": "file_expired", "message": "The download has expired."})

    return FileResponse(
        file_record.object_key,
        filename=file_record.download_filename or f"media.{job.requested_format or 'bin'}",
        media_type=file_record.mime_type,
    )
