from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from app.ai.cinematography.analyzer import cache_key_for
from app.ai.providers.vision import get_provider, provider_status
from app.core.config import settings
from app.core.exceptions import NotFoundError, ProviderUnavailableError
from app.core.logging import get_logger
from app.rendering.camera import ken_burns_start_end
from app.repositories.content import AiUsageRepository, AnalysisRepository
from app.repositories.projects import (
    AssetRepository,
    PanelRepository,
    ProjectRepository,
    ShotRepository,
)
from app.schemas.analysis import PanelAnalysis
from app.schemas.timeline import CameraKeyframe, ClipTransition
from app.storage import get_storage
from app.utils import seconds_to_frames, utcnow

logger = get_logger(__name__)

ProgressCb = Callable[[str, float, str], Awaitable[None]]


def analysis_to_shot_fields(
    analysis: PanelAnalysis, *, duration_frames: int, fps: int
) -> dict[str, Any]:
    movement = analysis.recommendation.camera_movement
    focus = analysis.observations.visual_focus
    start, end = ken_burns_start_end(
        movement.type, movement.intensity, focus.x, focus.y
    )
    if movement.type == "static":
        start = {"x": focus.x, "y": focus.y, "scale": 1.0}
        end = dict(start)
    keyframes = [
        CameraKeyframe(
            time_frames=0,
            position={"x": start["x"], "y": start["y"]},
            scale=start["scale"],
            rotation=0,
            easing=movement.easing,
        ).model_dump(),
        CameraKeyframe(
            time_frames=max(1, duration_frames - 1),
            position={"x": end["x"], "y": end["y"]},
            scale=end["scale"],
            rotation=0,
            easing=movement.easing,
        ).model_dump(),
    ]
    if movement.type == "handheld":
        for keyframe in keyframes:
            keyframe["shake"] = max(0.2, movement.intensity)
    transition_frames = seconds_to_frames(
        analysis.recommendation.transition.duration_seconds, fps
    )
    return {
        "shot_size": analysis.cinematography.shot_size,
        "camera_angle": analysis.cinematography.camera_angle,
        "composition_tags": list(analysis.cinematography.composition_tags),
        "narrative_purpose": analysis.cinematography.narrative_purpose,
        "duration_frames": duration_frames,
        "camera_movement": movement.type,
        "camera_keyframes": keyframes,
        "transition_out": ClipTransition(
            type=analysis.recommendation.transition.type,
            duration_frames=transition_frames,
        ).model_dump(),
        "confidence": analysis.semantic_confidence,
        "description": analysis.observations.description,
    }


class AnalysisService:
    def __init__(self) -> None:
        self.projects = ProjectRepository()
        self.panels = PanelRepository()
        self.shots = ShotRepository()
        self.assets = AssetRepository()
        self.analyses = AnalysisRepository()
        self.usage = AiUsageRepository()
        self.storage = get_storage()

    async def analyze_panels(
        self,
        *,
        project_id: str,
        owner_id: str,
        panel_ids: list[str] | None = None,
        provider_id: str | None = None,
        force: bool = False,
        consent_remote: bool = False,
        job_id: str | None = None,
        progress_cb: ProgressCb | None = None,
    ) -> int:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        panels = await self.panels.list_project(project_id)
        if panel_ids:
            selected = set(panel_ids)
            panels = [panel for panel in panels if panel["id"] in selected]
        fps = int(project.get("settings", {}).get("fps", 24))
        pacing = project.get("settings", {}).get("pacing", "cinematic")
        target = project.get("settings", {}).get("target_duration_seconds")
        provider = get_provider(provider_id)
        analyzed = 0
        for index, panel in enumerate(panels):
            if progress_cb:
                await progress_cb(
                    "analysis",
                    5 + (index / max(1, len(panels))) * 85,
                    f"Analyzing panel {index + 1} of {len(panels)}",
                )
            asset = await self.assets.get(panel["asset_id"], owner_id=owner_id)
            if not asset:
                continue
            data = await self.storage.read_bytes(asset["storage_key"])
            config = {
                "pacing": pacing,
                "order": panel["order"],
                "total": len(panels),
                "target_duration_seconds": target,
            }
            key = cache_key_for(data, provider.id, provider.model_id, settings.ai_prompt_version, config)
            cached = None if force else await self.analyses.find_cached(key, panel_id=panel["id"])
            did_fallback = False
            if cached:
                try:
                    result = PanelAnalysis.model_validate(cached["result"])
                except Exception:  # noqa: BLE001
                    cached = None
            if not cached:
                started = time.perf_counter()
                try:
                    result = await asyncio.wait_for(
                        provider.analyze_panel(
                            data,
                            {
                                "panel_id": panel["id"],
                                "pacing": pacing,
                                "order": panel["order"],
                                "total": len(panels),
                                "annotations": [],
                                "target_duration_seconds": target,
                                "consent_remote_processing": consent_remote,
                            },
                        ),
                        timeout=settings.ai_timeout_seconds,
                    )
                    success = True
                except (TimeoutError, ProviderUnavailableError, Exception) as exc:  # noqa: BLE001
                    logger.warning(
                        "ai_provider_fallback",
                        extra={"event": "ai_provider_fallback", "reason": str(exc)[:300]},
                    )
                    from app.ai.providers.vision import RuleBasedProvider

                    result = await RuleBasedProvider().analyze_panel(
                        data,
                        {
                            "panel_id": panel["id"],
                            "pacing": pacing,
                            "order": panel["order"],
                            "total": len(panels),
                            "annotations": [],
                            "target_duration_seconds": target,
                        },
                    )
                    result.uncertainty.reason = (
                        (result.uncertainty.reason + " ") if result.uncertainty.reason else ""
                    ) + f"Provider fallback: {str(exc)[:180]}"
                    success = False
                    did_fallback = True
                elapsed = time.perf_counter() - started
                key = cache_key_for(data, result.provider, result.model_id, result.prompt_version, config)
                created = await self.analyses.create_analysis(
                    project_id=project_id,
                    panel_id=panel["id"],
                    owner_id=owner_id,
                    cache_key=key,
                    provider=result.provider,
                    model_id=result.model_id,
                    prompt_version=result.prompt_version,
                    result=result.model_dump(mode="json"),
                )
                await self.usage.record(
                    user_id=owner_id,
                    project_id=project_id,
                    panel_id=panel["id"],
                    provider=result.provider,
                    model_id=result.model_id,
                    duration_seconds=elapsed,
                    success=success,
                )
                _ = created
            else:
                result = PanelAnalysis.model_validate(cached["result"])
            duration_frames = max(6, seconds_to_frames(result.recommendation.duration_seconds, fps))
            fields = analysis_to_shot_fields(result, duration_frames=duration_frames, fps=fps)
            shot = await self.shots.by_panel(panel["id"])
            if shot and not force and shot.get("review_status") in {"accepted", "modified"}:
                pass
            elif shot:
                await self.shots.update(shot["id"], fields, owner_id=owner_id)
            else:
                shot = await self.shots.create_shot(
                    {
                        "project_id": panel["project_id"],
                        "panel_id": panel["id"],
                        "owner_id": owner_id,
                        "order": panel["order"],
                        "name": f"Shot {panel['order'] + 1:02d}",
                        "source": "ai",
                        "review_status": "pending",
                        **fields,
                        "created_at": utcnow(),
                        "updated_at": utcnow(),
                    }
                )
            await self.panels.update(
                panel["id"],
                {"shot_id": shot["id"], "analysis_status": "analyzed"},
                owner_id=owner_id,
            )
            analyzed += 1
            if did_fallback:
                result.uncertainty.level = "high"
        await self.projects.update(
            project_id, {"status": "ready" if not job_id else "processing"}, owner_id=owner_id
        )
        if progress_cb:
            await progress_cb("analysis", 95, "Analysis complete")
        return analyzed

    async def latest_analysis(self, panel_id: str, owner_id: str) -> dict[str, Any]:
        panel = await self.panels.get(panel_id, owner_id=owner_id)
        if not panel:
            raise NotFoundError("Panel not found", code="panel_not_found")
        record = await self.analyses.latest_for_panel(panel_id)
        if not record:
            raise NotFoundError("No analysis for this panel", code="analysis_not_found")
        return record

    async def project_analyses(self, project_id: str, owner_id: str) -> list[dict[str, Any]]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        return await self.analyses.list_project(project_id)

    def providers(self) -> list[dict[str, Any]]:
        return provider_status()


RecordProgress = Callable[[str, float, str], None]


class TimelineGenerationService:
    def __init__(self) -> None:
        self.projects = ProjectRepository()
        self.panels = PanelRepository()
        self.shots = ShotRepository()
        self.snapshots = None

    async def generate(
        self,
        *,
        project_id: str,
        owner_id: str,
        pacing: str | None = None,
        target_duration_seconds: float | None = None,
        direction: str = "ltr",
    ) -> dict[str, Any]:
        from app.services.timeline import TimelineService

        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        panels = await self.panels.list_project(project_id)
        if not panels:
            raise NotFoundError("No panels to build a timeline from", code="no_panels")
        if direction == "rtl":
            panels = sorted(panels, key=lambda panel: -panel["order"])
            for index, panel in enumerate(panels):
                await self.panels.update(panel["id"], {"order": index})
        shots = await self.shots.list_project(project_id)
        shot_by_panel = {shot["panel_id"]: shot for shot in shots}
        missing = [panel for panel in panels if panel["id"] not in shot_by_panel]
        if missing:
            from app.services.analysis import AnalysisService

            await AnalysisService().analyze_panels(
                project_id=project_id,
                owner_id=owner_id,
                panel_ids=[panel["id"] for panel in missing],
                provider_id="rule_based",
            )
            shots = await self.shots.list_project(project_id)
            shot_by_panel = {shot["panel_id"]: shot for shot in shots}
        ordered_shots = []
        for panel in sorted(panels, key=lambda item: item["order"]):
            shot = shot_by_panel.get(panel["id"])
            if shot:
                shot["panel_asset_id"] = panel["asset_id"]
                ordered_shots.append(shot)
        if not ordered_shots:
            raise NotFoundError("Shots could not be generated", code="no_shots")
        fps = int(project.get("settings", {}).get("fps", 24))
        if pacing:
            for shot in ordered_shots:
                from app.ai.cinematography.analyzer import estimate_duration

                seconds = estimate_duration(
                    shot_size=shot["shot_size"],
                    complexity=0.12,
                    pacing=pacing,
                )
                shot["duration_frames"] = seconds_to_frames(seconds, fps)
        total_without_overlap = sum(shot["duration_frames"] for shot in ordered_shots)
        if target_duration_seconds:
            target_frames = seconds_to_frames(target_duration_seconds, fps)
            scale = target_frames / max(1, total_without_overlap)
            for shot in ordered_shots:
                shot["duration_frames"] = max(6, round(shot["duration_frames"] * scale))
        return await TimelineService().build_from_shots(
            project_id=project_id, owner_id=owner_id, shots=ordered_shots, fps=fps
        )
