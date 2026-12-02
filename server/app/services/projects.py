from __future__ import annotations

from typing import Any

from app.core.exceptions import NotFoundError
from app.repositories.content import (
    ExportRepository,
    RenderJobRepository,
    TimelineRepository,
)
from app.repositories.projects import (
    AssetRepository,
    PanelRepository,
    ProjectRepository,
    ShotRepository,
    StoryboardRepository,
)
from app.storage import get_storage
from app.utils import oid, utcnow


class ProjectService:
    def __init__(self) -> None:
        self.projects = ProjectRepository()
        self.assets = AssetRepository()
        self.panels = PanelRepository()
        self.shots = ShotRepository()
        self.storyboards = StoryboardRepository()
        self.timelines = TimelineRepository()
        self.jobs = RenderJobRepository()
        self.exports = ExportRepository()
        self.storage = get_storage()

    async def decorate(self, project: dict[str, Any]) -> dict[str, Any]:
        project_id = project["id"]
        panel_count = await self.panels.count_project(project_id)
        shots = await self.shots.list_project(project_id)
        timeline = await self.timelines.by_project(project_id)
        jobs = await self.jobs.list_project(project_id, limit=1)
        project["panel_count"] = panel_count
        project["shot_count"] = len(shots)
        project["total_frames"] = timeline.get("total_frames", 0) if timeline else 0
        project["last_job_status"] = jobs[0]["status"] if jobs else None
        return project

    async def get(self, project_id: str, user_id: str) -> dict[str, Any]:
        project = await self.projects.get(project_id, owner_id=user_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        return await self.decorate(project)

    async def create(
        self, user_id: str, title: str, description: str, settings: dict[str, Any]
    ) -> dict[str, Any]:
        project = await self.projects.create_project(user_id, title, description, settings)
        return await self.decorate(project)

    async def list(
        self,
        user_id: str,
        *,
        skip: int,
        limit: int,
        status: str | None = None,
        search: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        projects, total = await self.projects.list_project(
            owner_id=user_id, skip=skip, limit=limit, status=status, search=search
        )
        return [await self.decorate(project) for project in projects], total

    async def update(
        self, project_id: str, user_id: str, patch: dict[str, Any]
    ) -> dict[str, Any]:
        clean = {key: value for key, value in patch.items() if value is not None}
        project = await self.projects.update(project_id, clean, owner_id=user_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        return await self.decorate(project)

    async def delete(self, project_id: str, user_id: str) -> None:
        project = await self.projects.get(project_id, owner_id=user_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        await self.storage.delete_prefix(f"users/{user_id}/projects/{project_id}")
        project_oid = oid(project_id)
        for collection in (
            self.panels,
            self.shots,
            self.storyboards,
            self.timelines,
            self.jobs,
            self.exports,
        ):
            await collection.col.delete_many({"project_id": project_oid})
        from app.core.database import get_db

        db = get_db()
        await db.timeline_versions.delete_many({"project_id": project_oid})
        await db.analyses.delete_many({"project_id": project_oid})
        await db.assets.delete_many({"project_id": project_oid})
        await db.scenes.delete_many({"project_id": project_oid})
        await self.projects.delete(project_id, owner_id=user_id)

    async def duplicate(self, project_id: str, user_id: str) -> dict[str, Any]:
        source = await self.projects.get(project_id, owner_id=user_id)
        if not source:
            raise NotFoundError("Project not found", code="project_not_found")
        duplicated = await self.projects.create_project(
            user_id,
            f"{source['title']} (copy)",
            source.get("description", ""),
            source.get("settings", {}),
        )
        new_id = duplicated["id"]

        from app.services.assets import AssetService

        asset_service = AssetService()
        asset_map: dict[str, str] = {}
        for asset in await self.assets.all_for_project(project_id):
            try:
                data = await self.storage.read_bytes(asset["storage_key"])
            except Exception:  # noqa: BLE001
                continue
            created = await asset_service.store_bytes(
                owner_id=user_id,
                project_id=new_id,
                kind=asset["kind"],
                filename=asset["filename"],
                data=data,
                content_type=asset["content_type"],
                width=asset.get("width"),
                height=asset.get("height"),
                duration_seconds=asset.get("duration_seconds"),
                metadata=asset.get("metadata", {}),
            )
            asset_map[asset["id"]] = created["id"]

        storyboard_map: dict[str, str] = {}
        for page in await self.storyboards.list_project(project_id):
            created_page = await self.storyboards.create_page(
                project_id=new_id,
                owner_id=user_id,
                filename=page["filename"],
                asset_id=asset_map.get(page["asset_id"], page["asset_id"]),
                thumbnail_asset_id=asset_map.get(page.get("thumbnail_asset_id") or ""),
                width=page["width"],
                height=page["height"],
                content_type=page["content_type"],
                page_number=page["page_number"],
                mode=page.get("mode", "multi"),
            )
            await self.storyboards.update(
                created_page["id"],
                {
                    "status": page.get("status", "uploaded"),
                    "panel_count": page.get("panel_count", 0),
                    "detection_method": page.get("detection_method"),
                },
            )
            storyboard_map[page["id"]] = created_page["id"]

        panel_map: dict[str, str] = {}
        for panel in await self.panels.list_project(project_id):
            created_panel = await self.panels.create_panel(
                project_id=new_id,
                storyboard_id=storyboard_map.get(panel["storyboard_id"], panel["storyboard_id"]),
                owner_id=user_id,
                order=panel["order"],
                asset_id=asset_map.get(panel["asset_id"], panel["asset_id"]),
                thumbnail_asset_id=asset_map.get(panel.get("thumbnail_asset_id") or ""),
                width=panel["width"],
                height=panel["height"],
                source_bbox=panel.get("source_bbox", {}),
                confidence=panel.get("confidence", 1.0),
                detection_method=panel.get("detection_method", "manual"),
                label=panel.get("label", ""),
            )
            panel_map[panel["id"]] = created_panel["id"]

        shots = await self.shots.list_project(project_id)
        shot_map: dict[str, str] = {}
        for shot in shots:
            created_shot = await self.shots.create_shot(
                {
                    "project_id": oid(new_id),
                    "panel_id": oid(panel_map.get(shot["panel_id"], shot["panel_id"])),
                    "order": shot["order"],
                    "name": shot["name"],
                    "shot_size": shot["shot_size"],
                    "camera_angle": shot["camera_angle"],
                    "composition_tags": shot.get("composition_tags", []),
                    "narrative_purpose": shot.get("narrative_purpose", "unknown"),
                    "duration_frames": shot["duration_frames"],
                    "camera_movement": shot.get("camera_movement", "static"),
                    "camera_keyframes": shot.get("camera_keyframes", []),
                    "transition_out": shot.get("transition_out", {"type": "cut", "duration_frames": 0}),
                    "review_status": shot.get("review_status", "pending"),
                    "source": shot.get("source", "ai"),
                    "confidence": shot.get("confidence", 0.5),
                    "description": shot.get("description", ""),
                    "created_at": utcnow(),
                    "updated_at": utcnow(),
                }
            )
            shot_map[shot["id"]] = created_shot["id"]

        timeline = await self.timelines.by_project(project_id)
        if timeline:
            timeline.pop("id", None)
            timeline["project_id"] = oid(new_id)
            timeline["revision"] = 1
            timeline["created_at"] = utcnow()
            timeline["updated_at"] = utcnow()
            for track in timeline.get("tracks", []):
                for clip in track.get("clips", []):
                    if clip.get("shot_id"):
                        clip["shot_id"] = shot_map.get(clip["shot_id"], clip["shot_id"])
                    if clip.get("panel_id"):
                        clip["panel_id"] = panel_map.get(clip["panel_id"], clip["panel_id"])
                    if clip.get("asset_id"):
                        clip["asset_id"] = asset_map.get(clip["asset_id"], clip["asset_id"])
            await self.timelines.create_timeline(timeline)

        if source.get("cover_asset_id"):
            cover = asset_map.get(source["cover_asset_id"])
            if cover:
                await self.projects.update(new_id, {"cover_asset_id": oid(cover)}, owner_id=user_id)

        duplicated = await self.projects.get(new_id, owner_id=user_id) or duplicated
        return await self.decorate(duplicated)

    async def dashboard(self, user_id: str) -> dict[str, Any]:
        projects, _ = await self.projects.list_project(owner_id=user_id, skip=0, limit=6)
        decorated = [await self.decorate(project) for project in projects]
        all_projects = await self.projects.find_many({"owner_id": oid(user_id)}, limit=1000)
        ready = sum(1 for p in all_projects if p.get("status") == "ready")
        drafts = sum(1 for p in all_projects if p.get("status") == "draft")
        exports = await self.exports.list_owner(user_id, limit=6)
        storage_bytes = await self.assets.user_storage_bytes(user_id)
        active_jobs = await self.jobs.active_count(user_id)
        rendered = sum(1 for export in exports if export.get("kind") in {"mp4", "webm"})
        return {
            "project_count": len(all_projects),
            "draft_count": drafts,
            "ready_count": ready,
            "rendered_count": rendered,
            "active_jobs": active_jobs,
            "recent_projects": decorated,
            "recent_exports": exports,
            "storage_bytes": storage_bytes,
            "storage_limit_bytes": 2 * 1024 * 1024 * 1024,
        }
