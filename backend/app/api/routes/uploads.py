from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.processing import ProcessingHistory, ProcessingJob
from app.schemas.jobs import DownloadJobResponse
from app.services.upload_validation import validate_media_header
from app.services.video_converter import AUDIO_FORMATS, VIDEO_FORMATS
from app.workers.celery_app import celery_app

router = APIRouter(prefix="/uploads", tags=["Uploads"])
settings = get_settings()
CHUNK_SIZE_BYTES = 1024 * 1024
ALLOWED_QUALITIES = {"low", "medium", "high"}


@router.post("/jobs", response_model=DownloadJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_media_job(
    file: UploadFile = File(...),
    output_format: str = Form(...),
    quality: str = Form(default="medium"),
    db: Session = Depends(get_db),
):
    filename = Path(file.filename or "").name
    if not filename:
        raise HTTPException(status_code=422, detail={"code": "invalid_filename", "message": "A filename is required."})
    if output_format not in VIDEO_FORMATS | AUDIO_FORMATS:
        raise HTTPException(status_code=422, detail={"code": "invalid_format", "message": "The requested output format is not supported."})
    if quality not in ALLOWED_QUALITIES:
        raise HTTPException(status_code=422, detail={"code": "invalid_quality", "message": "The requested quality is not supported."})

    upload_directory = (Path(settings.storage_dir) / "uploads").resolve()
    upload_directory.mkdir(parents=True, exist_ok=True)
    source_id = uuid4()
    source_path: Path | None = None
    keep_source = False

    try:
        first_chunk = await file.read(CHUNK_SIZE_BYTES)
        if not first_chunk:
            raise HTTPException(status_code=422, detail={"code": "empty_file", "message": "The uploaded file is empty."})
        try:
            extension = validate_media_header(filename, first_chunk[:32])
        except ValueError as exc:
            raise HTTPException(status_code=415, detail={"code": "unsupported_media", "message": str(exc)}) from exc

        source_path = upload_directory / f"{source_id}{extension}"
        partial_path = source_path.with_suffix(source_path.suffix + ".part")
        total_bytes = len(first_chunk)
        if total_bytes > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail={"code": "file_too_large", "message": "The uploaded file exceeds the configured size limit."})

        with partial_path.open("wb") as target:
            target.write(first_chunk)
            while chunk := await file.read(CHUNK_SIZE_BYTES):
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(status_code=413, detail={"code": "file_too_large", "message": "The uploaded file exceeds the configured size limit."})
                target.write(chunk)
        partial_path.replace(source_path)

        job = ProcessingJob(
            job_type="convert",
            status="pending",
            progress=0,
            requested_format=output_format,
            requested_quality=quality,
        )
        db.add(job)
        db.flush()
        db.add(ProcessingHistory(job_id=job.id, from_status=None, to_status="pending", message="File uploaded"))
        db.commit()
        db.refresh(job)

        try:
            task = celery_app.send_task(
                "app.workers.tasks.process_uploaded_media_job",
                args=[str(job.id), str(source_path), output_format, quality, Path(filename).stem],
            )
        except Exception as exc:
            job.status = "failed"
            job.error_code = "queue_unavailable"
            job.error_message = "The background queue is unavailable."
            db.add(ProcessingHistory(job_id=job.id, from_status="pending", to_status="failed", message="Queue unavailable"))
            db.commit()
            raise HTTPException(status_code=503, detail={"code": "queue_unavailable", "message": "The background queue is unavailable."}) from exc

        job.celery_task_id = task.id
        db.commit()
        keep_source = True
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
        )
    finally:
        await file.close()
        if source_path is not None and not keep_source:
            source_path.unlink(missing_ok=True)
            source_path.with_suffix(source_path.suffix + ".part").unlink(missing_ok=True)
