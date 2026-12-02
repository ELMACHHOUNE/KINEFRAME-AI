from __future__ import annotations

import secrets
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "kineframe-development-secret-change-me-32chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Kineframe AI"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = False
    app_public_url: str = "http://localhost:5173"
    api_base_url: str = "/api/v1"

    mongodb_url: str = "mongodb://127.0.0.1:27017"
    mongodb_database: str = "kineframe"

    redis_url: str = "redis://127.0.0.1:6379/0"
    celery_broker_url: str = ""
    celery_result_backend: str = ""
    task_mode: Literal["auto", "celery", "inline"] = "auto"

    jwt_secret: str = DEV_SECRET
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7
    jwt_reset_token_expire_minutes: int = 30

    refresh_cookie_name: str = "kf_refresh"
    csrf_cookie_name: str = "kf_csrf"
    cookie_secure: bool = False

    storage_driver: Literal["local", "s3"] = "local"
    local_storage_path: str = "./storage"
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "kineframe"
    s3_secret_key: str = "kineframe-dev-secret"
    s3_bucket: str = "kineframe-media"
    s3_region: str = "us-east-1"

    ai_provider: Literal["rule_based", "local", "cloud"] = "rule_based"
    ai_model_id: str = "HuggingFaceTB/SmolVLM-500M-Instruct"
    ai_device: str = "auto"
    ai_api_base: str = "https://api.openai.com/v1"
    ai_api_key: str = ""
    ai_model_name: str = ""
    ai_remote_processing_enabled: bool = False
    ai_timeout_seconds: int = 120
    ai_prompt_version: str = "cinematic-v1"

    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    max_upload_size_mb: int = 50
    max_pdf_pages: int = 30
    max_image_pixels: int = 60_000_000
    max_render_duration_seconds: int = 300
    max_render_quota_per_user: int = 5

    default_video_fps: int = 24
    default_video_width: int = 1920
    default_video_height: int = 1080
    render_timeout_seconds: int = 900

    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://localhost:8080,http://localhost"
    rate_limit_per_minute: int = 240
    auth_rate_limit_per_minute: int = 20
    enable_docs: bool = True
    mail_provider: Literal["console", "smtp"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_from: str = "no-reply@kineframe.local"

    @field_validator("cors_origins")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate_production(self) -> list[str]:
        problems: list[str] = []
        if self.is_production:
            if self.jwt_secret in {DEV_SECRET, ""} or len(self.jwt_secret) < 32:
                problems.append("JWT_SECRET must be a strong 32+ character secret in production")
            if not self.cookie_secure:
                problems.append("COOKIE_SECURE must be true in production")
            if "*" in self.cors_origin_list:
                problems.append("CORS_ORIGINS must not contain '*' in production")
            if self.storage_driver == "s3" and not self.s3_secret_key:
                problems.append("S3 credentials are required when STORAGE_DRIVER=s3")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def development_secret() -> str:
    return secrets.token_urlsafe(48)
