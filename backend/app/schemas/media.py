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
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    bitrate_kbps: float | None = None
    size_bytes: int | None = None
    filesize_approx: int | None = None
    estimated_size_bytes: int | None = None
    size_source: str | None = None
    has_video: bool = False
    has_audio: bool = False
    mime_type: str | None = None


class MediaAnalysisRequest(BaseModel):
    url: HttpUrl


class MediaAnalysisResponse(BaseModel):
    id: str
    title: str
    platform: str
    duration_seconds: float | None = None
    thumbnail_url: str | None = None
    formats: list[MediaFormat]
    download_available: bool
    metadata_only: bool = False
    availability_message: str | None = None
    availability_code: str | None = None
