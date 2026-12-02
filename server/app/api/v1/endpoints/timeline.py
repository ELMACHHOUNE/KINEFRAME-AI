from __future__ import annotations

import copy
from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import Field

from app.core.exceptions import NotFoundError, ValidationError
from app.dependencies import get_current_user, get_owned_project
from app.schemas.auth import PyModel
from app.schemas.timeline import (
    ShotOut,
    ShotUpdate,
    Timeline,
    TimelineUpdate,
    TimelineVersionOut,
    compute_total_frames,
)
from app.services.projects import ProjectService
from app.services.timeline import TimelineService

router = APIRouter(tags=["timeline"])
service = TimelineService()
projects = ProjectService()


class AssistantRequest(PyModel):
    action: Literal[
        "tighten_pacing",
        "slow_down",
        "reduce_motion",
        "add_transitions",
        "emphasize_focus",
        "fit_duration",
        "reset_motion",
    ]
    target_seconds: float | None = Field(default=None, ge=1, le=300)


class AssistantProposal(PyModel):
    summary: str
    suggestions: list[str]
    timeline: Timeline


@router.get("/projects/{project_id}/timeline", response_model=Timeline)
async def get_timeline(project=Depends(get_owned_project), user=Depends(get_current_user)):
    return await service.get(project["id"], user["id"])


@router.put("/projects/{project_id}/timeline", response_model=Timeline)
async def update_timeline(
    payload: TimelineUpdate,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    return await service.update(project["id"], user["id"], payload)


@router.get("/projects/{project_id}/shots", response_model=list[ShotOut])
async def list_shots(project=Depends(get_owned_project)):
    return await service.shots.list_project(project["id"])


@router.patch("/shots/{shot_id}", response_model=ShotOut)
async def patch_shot(shot_id: str, payload: ShotUpdate, user=Depends(get_current_user)):
    patch = payload.model_dump(exclude_unset=True)
    if patch.get("camera_keyframes") is not None:
        patch["camera_keyframes"] = [
            item.model_dump(mode="json") if hasattr(item, "model_dump") else item
            for item in payload.camera_keyframes or []
        ]
    if patch.get("transition_out") is not None:
        patch["transition_out"] = payload.transition_out.model_dump(mode="json")
    return await service.patch_shot(shot_id, user["id"], patch)


@router.post(
    "/projects/{project_id}/timeline/versions",
    response_model=TimelineVersionOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_version(
    project=Depends(get_owned_project),
    label: str = "",
    user=Depends(get_current_user),
):
    return await service.create_version(project["id"], user["id"], label)


@router.get(
    "/projects/{project_id}/timeline/versions",
    response_model=list[TimelineVersionOut],
)
async def list_versions(project=Depends(get_owned_project), user=Depends(get_current_user)):
    return await service.list_versions(project["id"], user["id"])


@router.post(
    "/projects/{project_id}/timeline/versions/{version_id}/restore",
    response_model=Timeline,
)
async def restore_version(
    version_id: str,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    timeline = await service.restore_version(version_id, user["id"])
    if timeline.get("project_id") != project["id"]:
        raise NotFoundError("Version not found", code="version_not_found")
    return timeline


@router.post("/timeline/versions/{version_id}/restore", response_model=Timeline)
async def restore_version_by_id(
    version_id: str,
    user=Depends(get_current_user),
):
    return await service.restore_version(version_id, user["id"])


@router.post("/projects/{project_id}/assistant", response_model=AssistantProposal)
async def assistant(
    payload: AssistantRequest,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    timeline = await service.get(project["id"], user["id"])
    proposed = copy.deepcopy(timeline)
    tracks = proposed.get("tracks", [])
    video = next((track for track in tracks if track.get("type") == "video"), None)
    suggestions: list[str] = []
    if not video or not video.get("clips"):
        raise NotFoundError("Timeline has no video clips", code="empty_timeline")
    clips = video["clips"]
    if payload.action == "tighten_pacing":
        for clip in clips:
            clip["duration_frames"] = max(12, round(clip["duration_frames"] * 0.85))
        suggestions.append("Shortened every shot by roughly 15% while respecting the 12-frame floor.")
    elif payload.action == "slow_down":
        for clip in clips:
            clip["duration_frames"] = min(24000, round(clip["duration_frames"] * 1.2))
        suggestions.append("Extended every shot by about 20%. Check the total runtime before export.")
    elif payload.action == "reduce_motion":
        for clip in clips:
            keyframes = clip.get("camera_keyframes", [])
            if keyframes:
                anchor = keyframes[0]
                for keyframe in keyframes:
                    for axis in ("x", "y"):
                        start = float(anchor.get("position", {}).get(axis, 0.5))
                        current = float(keyframe.get("position", {}).get(axis, 0.5))
                        keyframe.setdefault("position", {})[axis] = start + (current - start) * 0.45
                    keyframe["scale"] = 1.0 + (float(keyframe.get("scale", 1.0)) - 1.0) * 0.5
        suggestions.append("Reduced camera travel and zoom amplitude by about half.")
    elif payload.action == "add_transitions":
        for clip in clips[:-1]:
            clip["transition_out"] = {"type": "cross_dissolve", "duration_frames": 6}
        suggestions.append("Added 6-frame cross dissolves between shots.")
    elif payload.action == "emphasize_focus":
        for clip in clips:
            keyframes = clip.get("camera_keyframes", [])
            if len(keyframes) >= 2:
                keyframes[-1]["scale"] = min(4.0, float(keyframes[-1].get("scale", 1.0)) + 0.08)
        suggestions.append("Pushed the final framing slightly closer on each shot.")
    elif payload.action == "reset_motion":
        for clip in clips:
            clip["camera_keyframes"] = [
                {
                    "time_frames": 0,
                    "position": {"x": 0.5, "y": 0.5},
                    "scale": 1.0,
                    "rotation": 0,
                    "easing": "ease_in_out",
                    "shake": 0,
                }
            ]
        suggestions.append("Reset all camera motion to a centered static frame.")
    elif payload.action == "fit_duration":
        if not payload.target_seconds:
            raise ValidationError("target_seconds is required for fit_duration")
        current_seconds = sum(clip["duration_frames"] for clip in clips) / int(proposed["fps"])
        scale = payload.target_seconds / max(0.1, current_seconds)
        for clip in clips:
            clip["duration_frames"] = max(6, round(clip["duration_frames"] * scale))
        suggestions.append(
            f"Scaled shot durations to hit approximately {payload.target_seconds:.1f} seconds."
        )
    cursor = 0
    for index, clip in enumerate(clips):
        clip["start_frame"] = cursor
        transition_frames = int((clip.get("transition_out") or {}).get("duration_frames", 0))
        overlap = transition_frames if index < len(clips) - 1 else 0
        cursor += int(clip["duration_frames"]) - min(overlap, int(clip["duration_frames"]) // 2)
    proposed["total_frames"] = compute_total_frames(Timeline.model_validate(proposed).tracks)
    if not proposed["total_frames"]:
        proposed["total_frames"] = cursor
    suggestions.append("Nothing is committed yet. Review the proposal, then apply it as a new timeline revision.")
    return AssistantProposal(
        summary=f"AI Director proposal: {payload.action.replace('_', ' ')}",
        suggestions=suggestions,
        timeline=Timeline.model_validate(proposed),
    )


@router.post("/projects/{project_id}/assistant/apply", response_model=Timeline)
async def apply_assistant(
    payload: TimelineUpdate,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    await service.create_version(project["id"], user["id"], "Before AI Director changes")
    return await service.update(project["id"], user["id"], payload)


@router.post("/projects/{project_id}/timeline/scene-markers", response_model=Timeline)
async def update_scene_markers(
    payload: TimelineUpdate,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    return await service.update(project["id"], user["id"], payload)

