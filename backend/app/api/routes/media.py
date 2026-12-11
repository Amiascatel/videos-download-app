from fastapi import APIRouter, HTTPException, status

from app.schemas.media import (
    MediaAnalysisRequest,
    MediaAnalysisResponse,
    MediaFormat,
)
from app.services.media_analyzer import analyze_media_url
from app.services.url_validator import UnsafeUrlError, validate_public_url

router = APIRouter(prefix="/media", tags=["Media"])


@router.post("/analyze", response_model=MediaAnalysisResponse)
async def analyze_media(payload: MediaAnalysisRequest):
    url = str(payload.url)
    try:
        validate_public_url(url)
        result = await analyze_media_url(url)
    except UnsafeUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "unsafe_url", "message": str(exc)},
        ) from exc

    if not result["accepted"]:
        raise HTTPException(
            status_code=result.get("failure_status", status.HTTP_422_UNPROCESSABLE_ENTITY),
            detail={"code": "analysis_unavailable", "message": result["reason"]},
        )

    formats = [
        MediaFormat(
            id=item["id"],
            container=item["container"],
            quality=item.get("quality"),
            size_bytes=item.get("size_bytes"),
            mime_type=item.get("mime_type"),
        )
        for item in result["formats"]
    ]
    return MediaAnalysisResponse(
        id=result.get("id", "direct"),
        title=result["title"],
        platform=result["platform"],
        formats=formats,
        thumbnail_url=result.get("thumbnail_url"),
        download_available=result["download_available"],
        metadata_only=result.get("metadata_only", False),
        availability_message=result.get("availability_message"),
    )
