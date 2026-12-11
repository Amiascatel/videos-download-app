from fastapi import APIRouter, HTTPException, status

from app.schemas.media import UrlValidationRequest, UrlValidationResponse
from app.services.url_validator import UnsafeUrlError, validate_public_url

router = APIRouter(prefix="/urls", tags=["URLs"])


@router.post("/validate", response_model=UrlValidationResponse)
def validate_url(payload: UrlValidationRequest):
    try:
        return UrlValidationResponse(**validate_public_url(str(payload.url)))
    except UnsafeUrlError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "unsafe_url",
                "message": str(exc),
            },
        ) from exc
