from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.schemas.media import (
    MediaAnalysisRequest,
    MediaAnalysisResponse,
    MediaFormat,
)
from app.services.media_analyzer import analyze_media_url
from app.services.url_validator import UnsafeUrlError, validate_public_url
from app.database import get_db
from app.models.user import User
from app.integrations.youtube_session import decrypt_session, YouTubeSessionError
from app.security.auth import get_optional_user

router = APIRouter(prefix="/media", tags=["Media"])


@router.post("/analyze", response_model=MediaAnalysisResponse)
async def analyze_media(payload: MediaAnalysisRequest, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    url = str(payload.url)
    try:
        validate_public_url(url)
        cookie_export = decrypt_session(user.youtube_session_encrypted) if user and user.youtube_session_encrypted else None
        result = await analyze_media_url(url, cookie_export=cookie_export)
    except UnsafeUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "unsafe_url", "message": str(exc)},
        ) from exc
    except YouTubeSessionError as exc:
        raise HTTPException(status_code=503, detail={"code": "youtube_session_unavailable", "message": str(exc)}) from exc

    if not result["accepted"]:
        raise HTTPException(
            status_code=result.get("failure_status", status.HTTP_422_UNPROCESSABLE_ENTITY),
            detail={"code": result.get("failure_code", "analysis_unavailable"), "message": result["reason"]},
        )

    formats = [
        MediaFormat(
            id=item["id"],
            container=item["container"],
            quality=item.get("quality"),
            height=item.get("height"),
            fps=item.get("fps"),
            video_codec=item.get("video_codec"),
            audio_codec=item.get("audio_codec"),
            bitrate_kbps=item.get("bitrate_kbps"),
            size_bytes=item.get("size_bytes"),
            filesize_approx=item.get("filesize_approx"),
            estimated_size_bytes=item.get("estimated_size_bytes"),
            size_source=item.get("size_source"),
            has_video=item.get("has_video", False),
            has_audio=item.get("has_audio", False),
            mime_type=item.get("mime_type"),
        )
        for item in result["formats"]
    ]
    return MediaAnalysisResponse(
        id=result.get("id", "direct"),
        title=result["title"],
        platform=result["platform"],
        duration_seconds=result.get("duration_seconds"),
        formats=formats,
        thumbnail_url=result.get("thumbnail_url"),
        download_available=result["download_available"],
        metadata_only=result.get("metadata_only", False),
        availability_message=result.get("availability_message"),
        availability_code=result.get("availability_code"),
    )
