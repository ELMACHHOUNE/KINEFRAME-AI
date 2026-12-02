from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.auth import PyModel

ShotSize = Literal[
    "extreme_wide_shot",
    "wide_shot",
    "full_shot",
    "medium_long_shot",
    "medium_shot",
    "medium_close_up",
    "close_up",
    "extreme_close_up",
    "insert_shot",
]
CameraAngle = Literal[
    "eye_level",
    "high_angle",
    "low_angle",
    "dutch_angle",
    "birds_eye",
    "worms_eye",
    "over_the_shoulder",
    "point_of_view",
]
CompositionTag = Literal[
    "establishing_shot",
    "two_shot",
    "over_the_shoulder",
    "point_of_view",
    "eye_level",
    "high_angle",
    "low_angle",
    "dutch_angle",
    "birds_eye",
    "worms_eye",
    "centered",
    "rule_of_thirds",
]
CameraMovementType = Literal[
    "static",
    "pan_left",
    "pan_right",
    "tilt_up",
    "tilt_down",
    "zoom_in",
    "zoom_out",
    "dolly_in",
    "dolly_out",
    "tracking",
    "vertical",
    "handheld",
    "custom",
]
TransitionType = Literal["cut", "fade_in", "fade_out", "cross_dissolve", "dip_to_black", "dip_to_white", "wipe"]
EasingType = Literal["linear", "ease_in", "ease_out", "ease_in_out"]
UncertaintyLevel = Literal["low", "medium", "high"]
NarrativePurpose = Literal[
    "establish_scene",
    "introduce_character",
    "reveal_detail",
    "build_tension",
    "deliver_dialogue",
    "show_reaction",
    "transition",
    "climax",
    "resolution",
    "unknown",
]


class Point(PyModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class Framing(PyModel):
    x: float = Field(default=0.5, ge=0, le=1)
    y: float = Field(default=0.5, ge=0, le=1)
    scale: float = Field(default=1.0, ge=0.5, le=4.0)


class CameraMovement(PyModel):
    type: CameraMovementType = "static"
    intensity: float = Field(default=0.1, ge=0, le=1)
    easing: EasingType = "ease_in_out"
    start: Framing = Field(default_factory=Framing)
    end: Framing = Field(default_factory=Framing)


class Transition(PyModel):
    type: TransitionType = "cut"
    duration_seconds: float = Field(default=0.0, ge=0, le=2.0)


class Observations(PyModel):
    description: str = ""
    subjects: list[str] = Field(default_factory=list)
    visible_action: str | None = None
    visual_focus: Point = Field(default_factory=lambda: Point(x=0.5, y=0.5))
    annotations: list[str] = Field(default_factory=list)
    environment: str | None = None
    foreground: str | None = None
    background: str | None = None


class Cinematography(PyModel):
    shot_size: ShotSize = "medium_shot"
    camera_angle: CameraAngle = "eye_level"
    composition_tags: list[CompositionTag] = Field(default_factory=list)
    narrative_purpose: NarrativePurpose = "unknown"


class Recommendation(PyModel):
    duration_seconds: float = Field(default=3.0, ge=0.5, le=20)
    camera_movement: CameraMovement = Field(default_factory=CameraMovement)
    transition: Transition = Field(default_factory=Transition)


class Uncertainty(PyModel):
    level: UncertaintyLevel = "medium"
    requires_review: bool = True
    reason: str = ""


class PanelAnalysis(PyModel):
    panel_id: str
    observations: Observations
    cinematography: Cinematography
    recommendation: Recommendation
    uncertainty: Uncertainty
    provider: str = "rule_based"
    model_id: str = "rule-based-v1"
    prompt_version: str = "cinematic-v1"
    semantic_confidence: float = Field(default=0.5, ge=0, le=1)
    created_at: datetime | None = None

    @field_validator("panel_id")
    @classmethod
    def _panel(cls, value: str) -> str:
        if not value:
            raise ValueError("panel_id required")
        return value


class AnalysisOut(PyModel):
    id: str
    project_id: str
    panel_id: str
    result: PanelAnalysis
    cache_key: str
    provider: str
    model_id: str
    is_cached: bool = False
    created_at: datetime


class AnalyzeRequest(PyModel):
    panel_ids: list[str] | None = None
    force: bool = False
    provider: str | None = None
    consent_remote_processing: bool = False


class AnalyzeResult(PyModel):
    job_id: str
    panel_count: int
    message: str


class ShotCameraSuggestion(PyModel):
    shot_id: str
    camera_movement: CameraMovement
    confidence: float = Field(default=0.5, ge=0, le=1)
    rationale: str = ""


class ShotDurationSuggestion(PyModel):
    shot_id: str
    duration_frames: int = Field(ge=1, le=24000)
    duration_seconds: float = Field(ge=0.5, le=20)
    fps: int = Field(ge=1, le=120)
    rationale: str = ""


class TimelineGenerateRequest(PyModel):
    pacing: Literal["fast_action", "cinematic", "dramatic", "documentary", "artistic_slow"] | None = None
    target_duration_seconds: float | None = Field(default=None, ge=1, le=300)
    direction: Literal["ltr", "rtl"] = "ltr"


class SequenceContinuity(PyModel):
    scene_change_probability: float = Field(ge=0, le=1)
    visual_similarity: float = Field(ge=0, le=1)
    suggested_transition: TransitionType = "cut"
    notes: list[str] = Field(default_factory=list)
