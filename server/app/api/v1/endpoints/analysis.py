from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.core.exceptions import NotFoundError
from app.dependencies import get_current_user, get_owned_project
from app.repositories.projects import PanelRepository
from app.schemas.analysis import (
    AnalysisOut,
    AnalyzeRequest,
    AnalyzeResult,
    PanelAnalysis,
    ShotCameraSuggestion,
    ShotDurationSuggestion,
    TimelineGenerateRequest,
)
from app.schemas.timeline import ShotOut, Timeline, TimelineGenerateResult
from app.services.analysis import AnalysisService, TimelineGenerationService
from app.services.jobs import JobService
from app.utils import seconds_to_frames
from app.workers.dispatcher import submit_task

router = APIRouter(tags=["analysis"])
service = AnalysisService()
generation = TimelineGenerationService()
jobs = JobService()
panels = PanelRepository()


@router.post(
    "/projects/{project_id}/analyze",
    response_model=AnalyzeResult,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_project(
    payload: AnalyzeRequest | None = None,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    payload = payload or AnalyzeRequest()
    job = await jobs.create(
        kind="analysis",
        project_id=project["id"],
        owner_id=user["id"],
        extra={
            "panel_ids": payload.panel_ids,
            "force": payload.force,
            "provider_id": payload.provider,
            "consent_remote": payload.consent_remote_processing,
        },
    )
    await submit_task("analysis", {"job_id": job["id"]})
    count = len(payload.panel_ids) if payload.panel_ids else len(
        await service.panels.list_project(project["id"])
    )
    return AnalyzeResult(
        job_id=job["id"], panel_count=count, message="Cinematography analysis queued"
    )


@router.post(
    "/panels/{panel_id}/analyze",
    response_model=AnalyzeResult,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_panel(
    panel_id: str,
    payload: AnalyzeRequest | None = None,
    user=Depends(get_current_user),
):
    payload = payload or AnalyzeRequest()
    panel = await panels.get(panel_id, owner_id=user["id"])
    if not panel:
        raise NotFoundError("Panel not found", code="panel_not_found")
    job = await jobs.create(
        kind="analysis",
        project_id=panel["project_id"],
        owner_id=user["id"],
        extra={
            "panel_ids": [panel_id],
            "force": payload.force,
            "provider_id": payload.provider,
            "consent_remote": payload.consent_remote_processing,
        },
    )
    await submit_task("analysis", {"job_id": job["id"]})
    return AnalyzeResult(job_id=job["id"], panel_count=1, message="Panel analysis queued")


@router.get("/panels/{panel_id}/analysis", response_model=AnalysisOut)
async def get_panel_analysis(panel_id: str, user=Depends(get_current_user)):
    return await service.latest_analysis(panel_id, user["id"])


@router.get("/panels/{panel_id}/analysis/history", response_model=list[AnalysisOut])
async def get_analysis_history(panel_id: str, user=Depends(get_current_user)):
    panel = await panels.get(panel_id, owner_id=user["id"])
    if not panel:
        raise NotFoundError("Panel not found", code="panel_not_found")
    return await service.analyses.list_panel(panel_id)


@router.get("/projects/{project_id}/analyses", response_model=list[AnalysisOut])
async def project_analyses(project=Depends(get_owned_project), user=Depends(get_current_user)):
    return await service.project_analyses(project["id"], user["id"])


@router.post(
    "/projects/{project_id}/generate-timeline",
    response_model=TimelineGenerateResult,
)
async def generate_timeline(
    payload: TimelineGenerateRequest | None = None,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    payload = payload or TimelineGenerateRequest()
    timeline_doc = await generation.generate(
        project_id=project["id"],
        owner_id=user["id"],
        pacing=payload.pacing,
        target_duration_seconds=payload.target_duration_seconds,
        direction=payload.direction,
    )
    shots = await service.shots.list_project(project["id"])
    return TimelineGenerateResult(
        timeline=Timeline.model_validate(timeline_doc),
        shots=[ShotOut.model_validate(shot) for shot in shots],
        total_frames=timeline_doc.get("total_frames", 0),
    )


@router.post("/panels/{panel_id}/suggest", response_model=PanelAnalysis)
async def suggest_panel_cinematography(panel_id: str, user=Depends(get_current_user)):
    panel = await panels.get(panel_id, owner_id=user["id"])
    if not panel:
        raise NotFoundError("Panel not found", code="panel_not_found")
    await service.analyze_panels(
        project_id=panel["project_id"],
        owner_id=user["id"],
        panel_ids=[panel_id],
        provider_id="rule_based",
        force=True,
    )
    record = await service.latest_analysis(panel_id, user["id"])
    return record["result"]


async def _shot_and_analysis(shot_id: str, owner_id: str):
    shot = await service.shots.get(shot_id, owner_id=owner_id)
    if not shot:
        raise NotFoundError("Shot not found", code="shot_not_found")
    try:
        record = await service.latest_analysis(shot["panel_id"], owner_id)
    except NotFoundError:
        await service.analyze_panels(
            project_id=shot["project_id"],
            owner_id=owner_id,
            panel_ids=[shot["panel_id"]],
            provider_id="rule_based",
        )
        record = await service.latest_analysis(shot["panel_id"], owner_id)
    return shot, PanelAnalysis.model_validate(record["result"])


@router.post("/shots/{shot_id}/suggest-camera", response_model=ShotCameraSuggestion)
async def suggest_shot_camera(shot_id: str, user=Depends(get_current_user)):
    _, analysis = await _shot_and_analysis(shot_id, user["id"])
    return ShotCameraSuggestion(
        shot_id=shot_id,
        camera_movement=analysis.recommendation.camera_movement,
        confidence=analysis.semantic_confidence,
        rationale=analysis.uncertainty.reason or analysis.observations.description,
    )


@router.post("/shots/{shot_id}/suggest-duration", response_model=ShotDurationSuggestion)
async def suggest_shot_duration(shot_id: str, user=Depends(get_current_user)):
    shot, analysis = await _shot_and_analysis(shot_id, user["id"])
    project = await service.projects.get(shot["project_id"], owner_id=user["id"])
    fps = int((project or {}).get("settings", {}).get("fps", 24))
    duration_seconds = analysis.recommendation.duration_seconds
    return ShotDurationSuggestion(
        shot_id=shot_id,
        duration_frames=max(6, seconds_to_frames(duration_seconds, fps)),
        duration_seconds=duration_seconds,
        fps=fps,
        rationale=analysis.uncertainty.reason or analysis.observations.description,
    )
