from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MediaFlow API"
    environment: str = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    database_url: str = Field(
        default="postgresql+psycopg://mediaflow:mediaflow@localhost:5432/mediaflow",
        validation_alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://redis:6379/0", validation_alias="REDIS_URL")
    analysis_cache_ttl_seconds: int = Field(default=300, validation_alias="ANALYSIS_CACHE_TTL_SECONDS")
    cors_origins: list[str] = Field(
        default=["http://localhost:5173"],
        validation_alias="CORS_ORIGINS",
    )
    storage_dir: str = "./storage"
    max_upload_bytes: int = 2_147_483_648
    max_processing_seconds: int = 21_600
    jwt_secret: str = Field(
        default="change-this-development-secret",
        validation_alias="JWT_SECRET",
    )
    youtube_session_encryption_key: str | None = Field(default=None, validation_alias="YOUTUBE_SESSION_ENCRYPTION_KEY")


@lru_cache
def get_settings() -> Settings:
    return Settings()
