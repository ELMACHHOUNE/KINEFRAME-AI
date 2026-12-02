from __future__ import annotations

from typing import Any

from app.ai.cinematography.analyzer import cache_key_for
from app.repositories.content import AnalysisRepository
from app.repositories.projects import (
    AssetRepository,
    PanelRepository,
    ProjectRepository,
    ShotRepository,
    StoryboardRepository,
)
from app.schemas.analysis import (
    CameraMovement,
    Cinematography,
    Framing,
    Observations,
    PanelAnalysis,
    Point,
    Recommendation,
    Transition,
    Uncertainty,
)
from app.services.assets import AssetService
from app.services.demo_art import DEMO_SHOTS, build_panels, build_sheet
from app.services.timeline import TimelineService
from app.utils import oid, seconds_to_frames, utcnow

DEMO_TITLE = "The Last Frame - A Cinematic Storyboard"
DEMO_DESCRIPTION = (
    "A six-panel synthetic storyboard demonstrating KINEFRAME AI: a city at sunset, "
    "a character by a window, a letter, a reading, a reaction, and a departure."
)
GRID = [(40, 40), (680, 40), (1320, 40), (40, 560), (680, 560), (1320, 560)]


class DemoService:
    def __init__(self) -> None:
        self.projects = ProjectRepository()
        self.assets = AssetRepository()
        self.panels = PanelRepository()
        self.shots = ShotRepository()
        self.storyboards = StoryboardRepository()
        self.analyses = AnalysisRepository()
        self.asset_service = AssetService()

    async def find_demo(self, owner_id: str) -> dict[str, Any] | None:
        return await self.projects.find_one({"owner_id": oid(owner_id), "title": DEMO_TITLE})

    async def create_or_reset(self, owner_id: str, *, reset: bool = False) -> dict[str, Any]:
        existing = await self.find_demo(owner_id)
        if existing and not reset:
            from app.services.projects import ProjectService

            return await ProjectService().get(existing["id"], owner_id)
        if existing and reset:
            from app.services.projects import ProjectService

            await ProjectService().delete(existing["id"], owner_id)
        return await self.create(owner_id)

    async def create(self, owner_id: str) -> dict[str, Any]:
        from app.services.projects import ProjectService

        project = await ProjectService().create(
            owner_id,
            DEMO_TITLE,
            DEMO_DESCRIPTION,
            {
                "aspect_ratio": "16:9",
                "resolution": "1080p",
                "fps": 24,
                "pacing": "cinematic",
                "background_color": "#000000",
                "target_duration_seconds": 26,
            },
        )
        return await self.populate(project["id"], owner_id)

    async def populate(self, project_id: str, owner_id: str) -> dict[str, Any]:
        panels = build_panels()
        sheet_bytes = build_sheet(panels)
        sheet_asset, sheet_thumb = await self.asset_service.store_image(
            owner_id=owner_id,
            project_id=project_id,
            kind="storyboard",
            filename="last-frame-storyboard-sheet.png",
            data=sheet_bytes,
            content_type="image/png",
        )
        page = await self.storyboards.create_page(
            project_id=project_id,
            owner_id=owner_id,
            filename="last-frame-storyboard-sheet.png",
            asset_id=sheet_asset["id"],
            thumbnail_asset_id=sheet_thumb["id"] if sheet_thumb else None,
            width=sheet_asset.get("width") or 1920,
            height=sheet_asset.get("height") or 1080,
            content_type="image/png",
            page_number=1,
            mode="multi",
        )
        await self.storyboards.update(
            page["id"],
            {"status": "detected", "panel_count": len(panels), "detection_method": "demo_curated"},
        )
        shots: list[dict[str, Any]] = []
        sheet_width = sheet_asset.get("width") or 1920
        sheet_height = sheet_asset.get("height") or 1080
        for index, ((name, data), meta) in enumerate(zip(panels, DEMO_SHOTS, strict=False)):
            asset, thumb = await self.asset_service.store_image(
                owner_id=owner_id,
                project_id=project_id,
                kind="panel",
                filename=name,
                data=data,
                content_type="image/png",
            )
            x, y = GRID[index]
            panel = await self.panels.create_panel(
                project_id=project_id,
                storyboard_id=page["id"],
                owner_id=owner_id,
                order=index,
                asset_id=asset["id"],
                thumbnail_asset_id=thumb["id"] if thumb else None,
                width=asset.get("width") or 1280,
                height=asset.get("height") or 720,
                source_bbox={
                    "x": round(x / sheet_width, 4),
                    "y": round(y / sheet_height, 4),
                    "width": round(560 / sheet_width, 4),
                    "height": round(315 / sheet_height, 4),
                },
                confidence=1.0,
                detection_method="demo_curated",
                label=f"Panel {index + 1:02d}",
            )
            analysis = self._analysis_for(index, panel["id"], meta, owner_id)
            cache_key = cache_key_for(
                data, "rule_based", "demo-cinematic-v1", "cinematic-v1", {"demo": index}
            )
            await self.analyses.create_analysis(
                project_id=project_id,
                panel_id=panel["id"],
                owner_id=owner_id,
                cache_key=cache_key,
                provider="rule_based",
                model_id="demo-cinematic-v1",
                prompt_version="cinematic-v1",
                result=analysis.model_dump(mode="json"),
            )
            from app.services.analysis import analysis_to_shot_fields

            duration_frames = seconds_to_frames(meta["duration"], 24)
            fields = analysis_to_shot_fields(
                analysis, duration_frames=duration_frames, fps=24
            )
            shot = await self.shots.create_shot(
                {
                    "project_id": panel["project_id"],
                    "panel_id": panel["id"],
                    "owner_id": owner_id,
                    "order": index,
                    "name": f"Shot {index + 1:02d}",
                    "source": "ai",
                    "review_status": "pending",
                    "panel_asset_id": asset["id"],
                    **fields,
                    "created_at": utcnow(),
                    "updated_at": utcnow(),
                },
            )
            await self.panels.update(
                panel["id"],
                {"shot_id": shot["id"], "analysis_status": "analyzed"},
                owner_id=owner_id,
            )
            shot["panel_asset_id"] = asset["id"]
            shots.append(shot)
        await self.projects.update(
            project_id, {"cover_asset_id": oid(shots[0]["panel_asset_id"])}, owner_id=owner_id
        )
        await TimelineService().build_from_shots(
            project_id=project_id, owner_id=owner_id, shots=shots, fps=24
        )
        from app.services.projects import ProjectService

        return await ProjectService().get(project_id, owner_id)

    def _analysis_for(self, index: int, panel_id: str, meta: dict[str, Any], owner_id: str) -> PanelAnalysis:
        focus_points = [
            Point(x=0.62, y=0.55),
            Point(x=0.38, y=0.42),
            Point(x=0.5, y=0.45),
            Point(x=0.56, y=0.55),
            Point(x=0.5, y=0.46),
            Point(x=0.55, y=0.48),
        ]
        focus = focus_points[index]
        from app.rendering.camera import ken_burns_start_end

        start, end = ken_burns_start_end(
            meta["camera_movement"], meta["intensity"], focus.x, focus.y
        )
        movement = CameraMovement(
            type=meta["camera_movement"],
            intensity=meta["intensity"],
            easing="ease_in_out",
            start=Framing(**start),
            end=Framing(**end),
        )
        return PanelAnalysis(
            panel_id=panel_id,
            observations=Observations(
                description=meta["description"],
                subjects=["character", "environment"] if index != 2 else ["letter", "hand"],
                visual_focus=focus,
                environment="interior" if index not in {0, 5} else "city / threshold",
            ),
            cinematography=Cinematography(
                shot_size=meta["shot_size"],
                camera_angle=meta["camera_angle"],
                composition_tags=meta["composition_tags"],
                narrative_purpose=meta["narrative_purpose"],
            ),
            recommendation=Recommendation(
                duration_seconds=meta["duration"],
                camera_movement=movement,
                transition=Transition(
                    type=meta["transition"],
                    duration_seconds=0.5 if meta["transition"] != "cut" else 0.0,
                ),
            ),
            uncertainty=Uncertainty(
                level="low",
                requires_review=True,
                reason="Curated demonstration storyboard with intentional camera suggestions.",
            ),
            provider="rule_based",
            model_id="demo-cinematic-v1",
            prompt_version="cinematic-v1",
            semantic_confidence=0.78,
        )
