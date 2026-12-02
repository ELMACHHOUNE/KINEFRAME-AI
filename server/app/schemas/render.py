from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.auth import PyModel

JobStatus = Literal["queued", "processing", "completed", "failed", "cancel_requested", "cancelled"]
JobKind = Literal["panel_detection", "analysis", "rendering", "export"]


class RenderSettings(PyModel):
    resolution: Literal["720p", "1080p", "4k"] = "1080p"
    fps: Literal[24, 25, 30] = 24
    aspect_ratio: Literal["16:9", "9:16", "1:1", "4:3", "2.39:1"] = "16:9"
    format: Literal["mp4", "webm"] = "mp4"
    quality: Literal["draft", "standard", "high"] = "standard"
    bitrate: str = "auto"
    background_color: str = "#000000"
    include_audio: bool = True
    burn_captions: bool = False

    @field_validator("background_color")
    @classmethod
    def _color(cls, value: str) -> str:
        if not (value.startswith("#") and len(value) in {4, 7}):
            raise ValueError("background_color must be a hex color")
        return value


class RenderCreate(PyModel):
    settings: RenderSettings = Field(default_factory=RenderSettings)
    idempotency_key: str | None = Field(default=None, max_length=100)


class RenderJobOut(PyModel):
    id: str
    project_id: str
    owner_id: str
    kind: JobKind = "rendering"
    status: JobStatus = "queued"
    stage: str = "queued"
    progress: float = 0
    message: str = ""
    error: str | None = None
    result_export_id: str | None = None
    settings: RenderSettings | None = None
    idempotency_key: str | None = None
    attempts: int = 0
    max_attempts: int = 2
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime


class RenderJobList(PyModel):
    items: list[RenderJobOut]
    total: int


class AssetOut(PyModel):
    id: str
    project_id: str | None = None
    owner_id: str
    kind: Literal["image", "storyboard", "panel", "thumbnail", "audio", "video", "export", "other"]
    filename: str
    content_type: str
    size_bytes: int
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    sha256: str = ""
    created_at: datetime


class AssetList(PyModel):
    items: list[AssetOut]
    total: int


class ExportOut(PyModel):
    id: str
    project_id: str
    owner_id: str
    render_job_id: str | None = None
    asset_id: str
    kind: Literal[
        "mp4",
        "webm",
        "contact_sheet",
        "shot_list_csv",
        "timeline_json",
        "camera_report",
        "analysis_report",
        "pdf_report",
        "zip_package",
        "srt",
    ]
    filename: str
    size_bytes: int
    duration_seconds: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    download_url: str = ""
    created_at: datetime


class ExportList(PyModel):
    items: list[ExportOut]
    total: int


class ExportCreate(PyModel):
    kind: Literal[
        "contact_sheet",
        "shot_list_csv",
        "timeline_json",
        "camera_report",
        "analysis_report",
        "pdf_report",
        "zip_package",
        "srt",
    ]
