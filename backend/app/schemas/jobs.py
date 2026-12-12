from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class DownloadJobCreate(BaseModel):
    url: HttpUrl
    format: str = Field(pattern=r"^(mp4|webm|mkv|mp3|wav|aac|flac)$")
    quality: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    source_format_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    audio_format_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")


class DownloadJobResponse(BaseModel):
    id: UUID
    status: str
    progress: int
    progress_stage: str = "pending"
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    download_speed_bps: float | None = None
    eta_seconds: int | None = None
    requested_format: str | None
    requested_quality: str | None
    actual_size_bytes: int | None
    expires_at: str | None
    error_code: str | None = None
    error_message: str | None = None
