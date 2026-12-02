from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.auth import PyModel

StoryboardStatus = Literal["uploaded", "processing", "detected", "failed"]


class StoryboardOut(PyModel):
    id: str
    project_id: str
    owner_id: str
    filename: str
    page_number: int
    asset_id: str
    thumbnail_asset_id: str | None = None
    width: int
    height: int
    content_type: str
    status: StoryboardStatus = "uploaded"
    panel_count: int = 0
    mode: Literal["multi", "single"] = "multi"
    detection_method: str | None = None
    created_at: datetime
    updated_at: datetime


class StoryboardList(PyModel):
    items: list[StoryboardOut]
    total: int


class PanelOut(PyModel):
    id: str
    project_id: str
    storyboard_id: str
    owner_id: str
    order: int
    asset_id: str
    thumbnail_asset_id: str | None = None
    source_bbox: dict = Field(default_factory=dict)
    confidence: float = 1.0
    detection_method: str = "manual"
    width: int
    height: int
    label: str = ""
    notes: str = ""
    shot_id: str | None = None
    analysis_status: Literal["pending", "analyzed", "reviewed", "failed"] = "pending"
    created_at: datetime
    updated_at: datetime


class PanelList(PyModel):
    items: list[PanelOut]
    total: int


class PanelUpdate(PyModel):
    label: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)


class PanelCreateManual(PyModel):
    storyboard_id: str
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0.01, le=1)
    height: float = Field(gt=0.01, le=1)


class PanelReorderIn(PyModel):
    panel_ids: list[str] = Field(min_length=1)


class ReadingOrderIn(PyModel):
    direction: Literal["ltr", "rtl"] = "ltr"


class DetectionResult(PyModel):
    storyboard_id: str
    job_id: str
    panel_count: int
    message: str


class UploadResult(PyModel):
    storyboard: StoryboardOut
    job_id: str | None = None


class UploadBatch(PyModel):
    items: list[StoryboardOut]
    job_ids: list[str] = Field(default_factory=list)
    message: str = ""
