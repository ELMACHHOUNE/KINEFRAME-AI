from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.auth import PyModel

AspectRatio = Literal["16:9", "9:16", "1:1", "4:3", "2.39:1"]
Resolution = Literal["720p", "1080p", "4k"]
Pacing = Literal["fast_action", "cinematic", "dramatic", "documentary", "artistic_slow"]
ProjectStatus = Literal["draft", "processing", "ready", "archived"]


class ProjectSettings(PyModel):
    aspect_ratio: AspectRatio = "16:9"
    resolution: Resolution = "1080p"
    fps: Literal[24, 25, 30] = 24
    pacing: Pacing = "cinematic"
    background_color: str = "#000000"
    target_duration_seconds: float | None = Field(default=None, ge=1, le=300)

    @field_validator("background_color")
    @classmethod
    def _color(cls, value: str) -> str:
        value = value.strip()
        if not (value.startswith("#") and len(value) in {4, 7}):
            raise ValueError("background_color must be a hex color")
        return value


class ProjectCreate(PyModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    settings: ProjectSettings = Field(default_factory=ProjectSettings)
    with_demo_content: bool = False

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return " ".join(value.split())


class ProjectUpdate(PyModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus | None = None
    settings: ProjectSettings | None = None


class ProjectOut(PyModel):
    id: str
    owner_id: str
    title: str
    description: str = ""
    status: ProjectStatus = "draft"
    cover_asset_id: str | None = None
    settings: ProjectSettings
    created_at: datetime
    updated_at: datetime
    panel_count: int = 0
    shot_count: int = 0
    total_frames: int = 0
    last_job_status: str | None = None


class ProjectList(PyModel):
    items: list[ProjectOut]
    total: int
    page: int
    page_size: int


class DashboardSummary(PyModel):
    project_count: int
    draft_count: int
    ready_count: int
    rendered_count: int
    active_jobs: int
    recent_projects: list[ProjectOut]
    recent_exports: list[dict]
    storage_bytes: int
    storage_limit_bytes: int
