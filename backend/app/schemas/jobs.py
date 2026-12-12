from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class DownloadJobCreate(BaseModel):
    url: HttpUrl
    format: str = Field(pattern=r"^(mp4|webm|mkv|mp3|wav|aac|flac)$")
    quality: str = Field(default="medium", pattern=r"^(low|medium|high)$")


class DownloadJobResponse(BaseModel):
    id: UUID
    status: str
    progress: int
    requested_format: str | None
    requested_quality: str | None
    actual_size_bytes: int | None
    expires_at: str | None
    error_code: str | None = None
    error_message: str | None = None
