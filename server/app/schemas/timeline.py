from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.analysis import (
    CameraAngle,
    CameraMovementType,
    EasingType,
    NarrativePurpose,
    ShotSize,
    TransitionType,
)
from app.schemas.auth import PyModel

TrackType = Literal["video", "audio", "caption"]
ReviewStatus = Literal["pending", "accepted", "rejected", "modified"]


class CameraKeyframe(PyModel):
    time_frames: int = Field(ge=0)
    position: dict = Field(default_factory=lambda: {"x": 0.5, "y": 0.5})
    scale: float = Field(default=1.0, ge=0.5, le=4.0)
    rotation: float = Field(default=0.0, ge=-35, le=35)
    easing: EasingType = "ease_in_out"
    shake: float = Field(default=0.0, ge=0, le=1)

    @field_validator("position")
    @classmethod
    def _position(cls, value: dict) -> dict:
        return {
            "x": min(1.0, max(0.0, float(value.get("x", 0.5)))),
            "y": min(1.0, max(0.0, float(value.get("y", 0.5)))),
        }


class ClipTransition(PyModel):
    type: TransitionType = "cut"
    duration_frames: int = Field(default=0, ge=0, le=96)


class TimelineClip(PyModel):
    id: str
    type: Literal["video", "audio", "caption"] = "video"
    shot_id: str | None = None
    panel_id: str | None = None
    asset_id: str | None = None
    name: str = ""
    start_frame: int = Field(default=0, ge=0)
    duration_frames: int = Field(default=24, ge=1, le=24000)
    camera_keyframes: list[CameraKeyframe] = Field(default_factory=list)
    transition_out: ClipTransition = Field(default_factory=ClipTransition)
    trim_start_frames: int = Field(default=0, ge=0)
    volume: float = Field(default=1.0, ge=0, le=2)
    fade_in_frames: int = Field(default=0, ge=0)
    fade_out_frames: int = Field(default=0, ge=0)
    text: str = ""
    muted: bool = False


class TimelineTrack(PyModel):
    id: str
    type: TrackType = "video"
    name: str = ""
    muted: bool = False
    locked: bool = False
    clips: list[TimelineClip] = Field(default_factory=list)


class SceneMarker(PyModel):
    id: str
    frame: int = Field(ge=0)
    label: str = ""


class Timeline(PyModel):
    id: str | None = None
    project_id: str
    revision: int = 1
    fps: int = Field(default=24, ge=1, le=120)
    width: int = Field(default=1920, ge=16, le=7680)
    height: int = Field(default=1080, ge=16, le=4320)
    aspect_ratio: str = "16:9"
    total_frames: int = Field(default=0, ge=0)
    tracks: list[TimelineTrack] = Field(default_factory=list)
    scene_markers: list[SceneMarker] = Field(default_factory=list)
    updated_at: datetime | None = None


class TimelineUpdate(PyModel):
    revision: int = Field(ge=1)
    fps: int = Field(default=24, ge=1, le=120)
    width: int = Field(default=1920, ge=16, le=7680)
    height: int = Field(default=1080, ge=16, le=4320)
    aspect_ratio: str = "16:9"
    tracks: list[TimelineTrack]
    scene_markers: list[SceneMarker] = Field(default_factory=list)


class TimelineVersionOut(PyModel):
    id: str
    project_id: str
    version: int
    total_frames: int
    label: str = ""
    created_at: datetime


class ShotOut(PyModel):
    id: str
    project_id: str
    panel_id: str
    order: int
    name: str
    shot_size: ShotSize
    camera_angle: CameraAngle
    composition_tags: list[str] = Field(default_factory=list)
    narrative_purpose: NarrativePurpose = "unknown"
    duration_frames: int = 72
    camera_movement: CameraMovementType = "static"
    camera_keyframes: list[CameraKeyframe] = Field(default_factory=list)
    transition_out: ClipTransition = Field(default_factory=ClipTransition)
    review_status: ReviewStatus = "pending"
    source: Literal["ai", "user", "default"] = "ai"
    confidence: float = Field(default=0.5, ge=0, le=1)
    description: str = ""
    created_at: datetime
    updated_at: datetime


class ShotUpdate(PyModel):
    name: str | None = Field(default=None, max_length=120)
    shot_size: ShotSize | None = None
    camera_angle: CameraAngle | None = None
    composition_tags: list[str] | None = None
    narrative_purpose: NarrativePurpose | None = None
    duration_frames: int | None = Field(default=None, ge=1, le=24000)
    camera_movement: CameraMovementType | None = None
    camera_keyframes: list[CameraKeyframe] | None = None
    transition_out: ClipTransition | None = None
    review_status: ReviewStatus | None = None
    description: str | None = Field(default=None, max_length=2000)


class TimelineGenerateResult(PyModel):
    timeline: Timeline
    shots: list[ShotOut]
    total_frames: int


# -- helper functions shared by server and tests ---------------------------------


def compute_total_frames(tracks: list[TimelineTrack]) -> int:
    video = next((t for t in tracks if t.type == "video"), None)
    if video is None or not video.clips:
        return 0
    clips = sorted(video.clips, key=lambda c: c.start_frame)
    total = 0
    for index, clip in enumerate(clips):
        end = clip.start_frame + clip.duration_frames
        if index < len(clips) - 1:
            overlap = min(clip.transition_out.duration_frames, clip.duration_frames // 2)
            end -= overlap
        total = max(total, end)
    return max(0, total)


def normalize_keyframes(keyframes: list[CameraKeyframe], duration_frames: int) -> list[CameraKeyframe]:
    if not keyframes:
        return []
    ordered = sorted(keyframes, key=lambda k: k.time_frames)
    result: list[CameraKeyframe] = []
    seen: set[int] = set()
    for frame in ordered:
        clamped = min(duration_frames, max(0, frame.time_frames))
        if clamped in seen:
            continue
        seen.add(clamped)
        frame = frame.model_copy(update={"time_frames": clamped})
        result.append(frame)
    if result and result[0].time_frames > 0:
        result.insert(0, result[0].model_copy(update={"time_frames": 0}))
    if result and result[-1].time_frames < duration_frames:
        result.append(result[-1].model_copy(update={"time_frames": duration_frames}))
    return result


class TimelineValidationError(PyModel):
    message: str
