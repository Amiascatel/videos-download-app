from pydantic import BaseModel, Field, HttpUrl


class UrlValidationRequest(BaseModel):
    url: HttpUrl


class UrlValidationResponse(BaseModel):
    url: str
    platform: str
    is_direct_url: bool
    hostname: str


class MediaFormat(BaseModel):
    id: str
    container: str
    quality: str | None = None
    size_bytes: int | None = None
    mime_type: str | None = None


class MediaAnalysisRequest(BaseModel):
    url: HttpUrl


class MediaAnalysisResponse(BaseModel):
    id: str
    title: str
    platform: str
    duration_seconds: int | None = None
    thumbnail_url: str | None = None
    formats: list[MediaFormat]
    download_available: bool
    metadata_only: bool = False
    availability_message: str | None = None
    availability_code: str | None = None
