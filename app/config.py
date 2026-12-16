from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_key: str
    app_version: str = "dev"
    log_level: str = "INFO"
    max_upload_mb: int = Field(default=10, ge=1, le=100)
    max_pixels: int = Field(default=16_000_000, ge=1_000)
    max_concurrent_jobs: int = Field(default=2, ge=1, le=32)
    rate_limit_per_minute: int = Field(default=120, ge=1)
    metrics_port: int = Field(default=9100, ge=0, le=65535)

    @field_validator("api_key")
    @classmethod
    def check_key(cls, value: str) -> str:
        if len(value) < 24:
            raise ValueError("API_KEY must contain at least 24 characters")
        if not value.isascii():
            raise ValueError("API_KEY must contain ASCII characters only")
        return value

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
