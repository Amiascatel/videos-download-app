from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.processing import ProcessingJob
from app.models.user import AbuseReport, User
from app.security.auth import get_current_user

router = APIRouter(prefix="/admin", tags=["Administration"])


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"code": "forbidden", "message": "Administrator access is required."})
    return user


@router.get("/users")
def list_users(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    users = db.query(User).order_by(User.created_at.desc()).limit(500).all()
    return [{"id": str(user.id), "email": user.email, "display_name": user.display_name, "role": user.role, "is_active": user.is_active} for user in users]


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    jobs = db.query(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(500).all()
    return [{"id": str(job.id), "status": job.status, "progress": job.progress, "job_type": job.job_type, "created_at": job.created_at.isoformat()} for job in jobs]


@router.get("/system")
def system_summary(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    total = db.query(func.count(ProcessingJob.id)).scalar() or 0
    failed = db.query(func.count(ProcessingJob.id)).filter(ProcessingJob.status == "failed").scalar() or 0
    users = db.query(func.count(User.id)).scalar() or 0
    return {"users": users, "jobs": total, "failed_jobs": failed}


@router.get("/reports")
def list_reports(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    reports = db.query(AbuseReport).order_by(AbuseReport.created_at.desc()).limit(500).all()
    return [{"id": str(report.id), "reason": report.reason, "status": report.status, "created_at": report.created_at.isoformat()} for report in reports]
