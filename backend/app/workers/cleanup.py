from datetime import datetime, timezone

from app.database import SessionLocal
from app.models.processing import FileRecord, ProcessingJob
from app.services.storage_service import StorageService


def expire_files(storage_dir: str) -> int:
    db = SessionLocal()
    deleted = 0
    try:
        now = datetime.now(timezone.utc)
        records = db.query(FileRecord).filter(FileRecord.expires_at <= now, FileRecord.deleted_at.is_(None)).all()
        storage = StorageService(storage_dir)
        for record in records:
            storage.delete_if_exists(record.object_key)
            record.deleted_at = now
            deleted += 1
            job = db.get(ProcessingJob, record.job_id)
            if job is not None and job.status != "failed":
                job.status = "expired"
        db.commit()
        return deleted
    finally:
        db.close()
