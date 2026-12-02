from __future__ import annotations

from app.schemas.analysis import (
    CameraMovement,
    Cinematography,
    Observations,
    PanelAnalysis,
    Point,
    Recommendation,
    Transition,
    Uncertainty,
)
from app.schemas.timeline import (
    CameraKeyframe,
    ClipTransition,
    TimelineClip,
    TimelineTrack,
    compute_total_frames,
    normalize_keyframes,
)
from app.services.analysis import analysis_to_shot_fields


def clip(start: int, duration: int, transition: int = 0) -> TimelineClip:
    return TimelineClip(
        id=f"clip-{start}",
        start_frame=start,
        duration_frames=duration,
        transition_out=ClipTransition(type="cross_dissolve", duration_frames=transition),
    )


def test_total_frames_accounts_for_transition_overlap() -> None:
    track = TimelineTrack(id="video", type="video", clips=[clip(0, 24, 6), clip(18, 24, 0)])

    assert compute_total_frames([track]) == 42


def test_total_frames_uses_video_track_only() -> None:
    video = TimelineTrack(id="video", type="video", clips=[clip(0, 48)])
    audio = TimelineTrack(id="audio", type="audio", clips=[clip(0, 240)])

    assert compute_total_frames([audio, video]) == 48


def test_keyframes_are_clamped_and_endpoints_added() -> None:
    frames = [
        CameraKeyframe(time_frames=20, position={"x": 0.2, "y": 0.2}, scale=1.4),
        CameraKeyframe(time_frames=120, position={"x": 0.8, "y": 0.8}, scale=1.8),
    ]

    normalized = normalize_keyframes(frames, 100)

    assert [item.time_frames for item in normalized] == [0, 20, 100]
    assert normalized[-1].scale == 1.8


def test_analysis_to_shot_fields_builds_valid_motion_keyframes() -> None:
    analysis = PanelAnalysis(
        panel_id="panel-1",
        observations=Observations(description="A character turns toward the door", visual_focus=Point(x=0.4, y=0.6)),
        cinematography=Cinematography(shot_size="medium_shot", camera_angle="eye_level"),
        recommendation=Recommendation(
            duration_seconds=3.0,
            camera_movement=CameraMovement(type="zoom_in", intensity=0.5),
            transition=Transition(type="cross_dissolve", duration_seconds=0.5),
        ),
        uncertainty=Uncertainty(level="low", requires_review=False, reason="clear"),
        semantic_confidence=0.8,
    )

    fields = analysis_to_shot_fields(analysis, duration_frames=72, fps=24)

    assert fields["duration_frames"] == 72
    assert fields["camera_movement"] == "zoom_in"
    assert [frame["time_frames"] for frame in fields["camera_keyframes"]] == [0, 71]
    assert fields["transition_out"]["duration_frames"] == 12
    assert fields["confidence"] == 0.8
