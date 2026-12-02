from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.auth import PyModel


class HealthOut(PyModel):
    status: Literal["ok", "degraded", "error"]
    app: str
    environment: str
    version: str = "0.1.0"
    checks: dict[str, Any] = Field(default_factory=dict)


class CapabilityOut(PyModel):
    ai_provider: str
    ai_capabilities: dict[str, Any]
    storage_driver: str
    task_mode: str
    redis_available: bool
    ffmpeg_available: bool
    ffprobe_available: bool
    gpu_available: bool
    max_upload_size_mb: int
    max_render_duration_seconds: int
    formats: list[str]
    resolutions: list[str]
    ai_providers: list[dict[str, Any]]


class NotificationOut(PyModel):
    id: str
    user_id: str
    type: str
    title: str
    message: str
    project_id: str | None = None
    read: bool = False
    created_at: datetime


class NotificationList(PyModel):
    items: list[NotificationOut]
    total: int
    unread: int


class AiUsageOut(PyModel):
    provider: str
    model_id: str
    calls: int
    errors: int
    total_seconds: float


class ProviderInfo(PyModel):
    id: str
    name: str
    mode: Literal["rule_based", "local", "cloud"]
    available: bool
    requires_credentials: bool
    requires_consent: bool
    description: str
    model_id: str


class SystemInfo(PyModel):
    version: str = "0.1.0"
    name: str = "Kineframe AI"
    tagline: str = "From Sketch to Motion."
    features: list[str] = Field(default_factory=list)
