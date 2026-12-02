from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Any

from app.ai.preprocessing.image import (
    load_image,
    to_jpeg_bytes,
)
from app.ai.vision.panels import (
    PanelCandidate,
    crop_panel,
    detect_panels,
    reading_order,
)
from app.core.exceptions import NotFoundError, ValidationError
from app.repositories.content import RenderJobRepository, TimelineRepository
from app.repositories.projects import (
    AssetRepository,
    PanelRepository,
    ProjectRepository,
    ShotRepository,
    StoryboardRepository,
)
from app.services.assets import AssetService
from app.services.files import pdf_to_images, validate_audio_bytes  # noqa: F401
from app.services.jobs import JobService
from app.storage import get_storage
from app.utils import new_id, oid, utcnow

ProgressCb = Callable[[str, float, str], Awaitable[None]]


class StoryboardService:
    def __init__(self) -> None:
        self.projects = ProjectRepository()
        self.storyboards = StoryboardRepository()
        self.panels = PanelRepository()
        self.assets = AssetRepository()
        self.shots = ShotRepository()
        self.timelines = TimelineRepository()
        self.jobs = RenderJobRepository()
        self.storage = get_storage()
        self.asset_service = AssetService()

    async def upload(
        self,
        *,
        project_id: str,
        owner_id: str,
        filename: str,
        data: bytes,
        content_type: str,
        mode: str = "multi",
    ) -> list[dict[str, Any]]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        if data.startswith(b"%PDF-"):
            pages = await asyncio.to_thread(pdf_to_images, data)
            original, _ = await self.asset_service.store_bytes(
                owner_id=owner_id,
                project_id=project_id,
                kind="storyboard",
                filename=filename,
                data=data,
                content_type="application/pdf",
                metadata={"pages": len(pages)},
            )
            _ = original
            results = []
            for index, page_bytes in enumerate(pages):
                next_page = await self.storyboards.next_page_number(project_id)
                page_name = f"{filename.rsplit('.', 1)[0]}-page-{index + 1}.png"
                asset, thumb = await self.asset_service.store_image(
                    owner_id=owner_id,
                    project_id=project_id,
                    kind="storyboard",
                    filename=page_name,
                    data=page_bytes,
                    content_type="image/png",
                )
                page = await self.storyboards.create_page(
                    project_id=project_id,
                    owner_id=owner_id,
                    filename=page_name,
                    asset_id=asset["id"],
                    thumbnail_asset_id=thumb["id"] if thumb else None,
                    width=asset.get("width") or 0,
                    height=asset.get("height") or 0,
                    content_type="image/png",
                    page_number=next_page,
                    mode=mode,
                )
                results.append(page)
            return results
        if not content_type:
            content_type = "image/png"
        asset, thumb = await self.asset_service.store_image(
            owner_id=owner_id,
            project_id=project_id,
            kind="storyboard",
            filename=filename,
            data=data,
            content_type=content_type,
        )
        next_page = await self.storyboards.next_page_number(project_id)
        page = await self.storyboards.create_page(
            project_id=project_id,
            owner_id=owner_id,
            filename=filename,
            asset_id=asset["id"],
            thumbnail_asset_id=thumb["id"] if thumb else None,
            width=asset.get("width") or 0,
            height=asset.get("height") or 0,
            content_type=content_type,
            page_number=next_page,
            mode=mode,
        )
        return [page]

    async def list_pages(self, project_id: str, owner_id: str) -> list[dict[str, Any]]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        return await self.storyboards.list_project(project_id)

    async def get_page(self, storyboard_id: str, owner_id: str) -> dict[str, Any]:
        page = await self.storyboards.get(storyboard_id, owner_id=owner_id)
        if not page:
            raise NotFoundError("Storyboard not found", code="storyboard_not_found")
        return page

    async def delete_page(self, storyboard_id: str, owner_id: str) -> None:
        page = await self.get_page(storyboard_id, owner_id)
        for panel in await self.panels.list_storyboard(storyboard_id):
            await self._delete_panel_internal(panel, owner_id, remove_timeline_clip=True)
        for asset_id in (page.get("asset_id"), page.get("thumbnail_asset_id")):
            await self._delete_asset(asset_id, owner_id)
        await self.storyboards.delete(storyboard_id, owner_id=owner_id)

    async def detect(
        self,
        *,
        storyboard_id: str,
        owner_id: str,
        job_id: str | None = None,
        progress_cb: ProgressCb | None = None,
    ) -> int:
        page = await self.get_page(storyboard_id, owner_id)
        if progress_cb:
            await progress_cb("loading", 8, "Loading storyboard")
        asset = await self.assets.get(page["asset_id"], owner_id=owner_id)
        if not asset:
            raise NotFoundError("Storyboard asset not found", code="asset_not_found")
        data = await self.storage.read_bytes(asset["storage_key"])
        previous_panels = await self.panels.list_storyboard(storyboard_id)
        for panel in previous_panels:
            await self._delete_panel_internal(panel, owner_id, remove_timeline_clip=False)
        if progress_cb:
            await progress_cb("detecting", 22, "Detecting storyboard frames")
        candidates, working = await asyncio.to_thread(detect_panels, data, page.get("mode", "multi"))
        ordered = reading_order(candidates, "ltr")
        start_order = await self.panels.next_order(page["project_id"])
        created = 0
        for index, candidate in enumerate(ordered):
            if progress_cb:
                await progress_cb(
                    "extracting",
                    30 + (index / max(1, len(ordered))) * 55,
                    f"Extracting panel {index + 1} of {len(ordered)}",
                )
            crop = await asyncio.to_thread(crop_panel, working, candidate)
            panel_asset, thumb = await self.asset_service.store_generated_image(
                owner_id=owner_id,
                project_id=page["project_id"],
                kind="panel",
                filename=f"{storyboard_id[:8]}-panel-{index + 1:02d}.png",
                data=await asyncio.to_thread(to_jpeg_bytes, crop, 95),
            )
            await self.panels.create_panel(
                project_id=page["project_id"],
                storyboard_id=storyboard_id,
                owner_id=owner_id,
                order=start_order + index,
                asset_id=panel_asset["id"],
                thumbnail_asset_id=thumb["id"] if thumb else None,
                width=panel_asset.get("width") or 0,
                height=panel_asset.get("height") or 0,
                source_bbox=candidate.as_norm(working.shape[1], working.shape[0]),
                confidence=candidate.confidence,
                detection_method=candidate.method,
                label=f"Panel {start_order + index + 1:02d}",
            )
            created += 1
        await self.storyboards.update(
            storyboard_id,
            {
                "status": "detected" if created else "failed",
                "panel_count": created,
                "detection_method": "contour+heuristic",
            },
        )
        panels = await self.panels.list_project(page["project_id"])
        first_panel = next((panel for panel in panels if panel.get("thumbnail_asset_id")), None)
        patch: dict[str, Any] = {"status": "processing"}
        if first_panel:
            patch["cover_asset_id"] = oid(first_panel["thumbnail_asset_id"])
        await self.projects.update(page["project_id"], patch, owner_id=owner_id)
        if progress_cb:
            await progress_cb("complete", 98, f"Detected {created} panels")
        return created

    async def add_manual_panel(
        self,
        *,
        storyboard_id: str,
        owner_id: str,
        x: float,
        y: float,
        width: float,
        height: float,
    ) -> dict[str, Any]:
        page = await self.get_page(storyboard_id, owner_id)
        asset = await self.assets.get(page["asset_id"], owner_id=owner_id)
        if not asset:
            raise NotFoundError("Storyboard asset not found", code="asset_not_found")
        data = await self.storage.read_bytes(asset["storage_key"])
        loaded = load_image(data)
        page_width, page_height = loaded.width, loaded.height
        if x + width > 1.001 or y + height > 1.001:
            raise ValidationError("Manual panel rectangle exceeds the page boundaries")
        candidate = PanelCandidate(
            x=int(x * page_width),
            y=int(y * page_height),
            width=max(8, int(width * page_width)),
            height=max(8, int(height * page_height)),
            confidence=1.0,
            method="manual",
        )
        crop = crop_panel(loaded.bgr, candidate, padding=0.0)
        panel_asset, thumb = await self.asset_service.store_generated_image(
            owner_id=owner_id,
            project_id=page["project_id"],
            kind="panel",
            filename=f"{storyboard_id[:8]}-manual-{new_id()}.png",
            data=to_jpeg_bytes(crop, 95),
        )
        order = await self.panels.next_order(page["project_id"])
        panel = await self.panels.create_panel(
            project_id=page["project_id"],
            storyboard_id=storyboard_id,
            owner_id=owner_id,
            order=order,
            asset_id=panel_asset["id"],
            thumbnail_asset_id=thumb["id"] if thumb else None,
            width=panel_asset.get("width") or 0,
            height=panel_asset.get("height") or 0,
            source_bbox={"x": x, "y": y, "width": width, "height": height},
            confidence=1.0,
            detection_method="manual",
            label=f"Panel {order + 1:02d}",
        )
        count = await self.panels.count_project(page["project_id"])
        await self.storyboards.update(storyboard_id, {"panel_count": count})
        return panel

    async def list_panels(self, storyboard_id: str, owner_id: str) -> list[dict[str, Any]]:
        await self.get_page(storyboard_id, owner_id)
        return await self.panels.list_storyboard(storyboard_id)

    async def project_panels(self, project_id: str, owner_id: str) -> list[dict[str, Any]]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        return await self.panels.list_project(project_id)

    async def update_panel(
        self, panel_id: str, owner_id: str, label: str | None, notes: str | None
    ) -> dict[str, Any]:
        panel = await self.panels.get(panel_id, owner_id=owner_id)
        if not panel:
            raise NotFoundError("Panel not found", code="panel_not_found")
        updated = await self.panels.update(
            panel_id, {"label": label, "notes": notes}, owner_id=owner_id
        )
        return updated or panel

    async def delete_panel(self, panel_id: str, owner_id: str) -> None:
        panel = await self.panels.get(panel_id, owner_id=owner_id)
        if not panel:
            raise NotFoundError("Panel not found", code="panel_not_found")
        await self._delete_panel_internal(panel, owner_id, remove_timeline_clip=True)
        remaining = await self.panels.list_project(panel["project_id"])
        await self.panels.set_orders(panel["project_id"], [item["id"] for item in remaining])
        await self.shots_reorder(panel["project_id"], remaining)

    async def shots_reorder(self, project_id: str, panels: list[dict[str, Any]]) -> None:
        for index, panel in enumerate(panels):
            if panel.get("shot_id"):
                await self.shots.update(panel["shot_id"], {"order": index})

    async def reorder(self, project_id: str, owner_id: str, panel_ids: list[str]) -> list[dict[str, Any]]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        panels = await self.panels.list_project(project_id)
        existing = {panel["id"] for panel in panels}
        if set(panel_ids) != existing:
            raise ValidationError("Reorder list must include every panel exactly once")
        await self.panels.set_orders(project_id, panel_ids)
        ordered = await self.panels.list_project(project_id)
        await self.shots_reorder(project_id, ordered)
        return ordered

    async def apply_reading_order(
        self, project_id: str, owner_id: str, direction: str = "ltr"
    ) -> list[dict[str, Any]]:
        panels = await self.project_panels(project_id, owner_id)
        if not panels:
            return []
        heights = [
            float((panel.get("source_bbox") or {}).get("height", 0.2)) for panel in panels
        ]
        tolerance = max(0.01, sorted(heights)[len(heights) // 2] * 0.55)
        rows: list[list[dict[str, Any]]] = []
        for panel in panels:
            bbox = panel.get("source_bbox") or {}
            center_y = float(bbox.get("y", 0)) + float(bbox.get("height", 0)) / 2
            for row in rows:
                row_center = sum(
                    float((item.get("source_bbox") or {}).get("y", 0))
                    + float((item.get("source_bbox") or {}).get("height", 0)) / 2
                    for item in row
                ) / len(row)
                if abs(center_y - row_center) <= tolerance:
                    row.append(panel)
                    break
            else:
                rows.append([panel])
        ordered: list[dict[str, Any]] = []
        for row in rows:
            ordered.extend(
                sorted(
                    row,
                    key=lambda item: (item.get("source_bbox") or {}).get("x", 0),
                    reverse=(direction == "rtl"),
                )
            )
        return await self.reorder(project_id, owner_id, [panel["id"] for panel in ordered])

    async def _delete_panel_internal(
        self, panel: dict[str, Any], owner_id: str, *, remove_timeline_clip: bool
    ) -> None:
        if panel.get("shot_id"):
            await self.shots.delete(panel["shot_id"], owner_id=owner_id)
        await self._delete_asset(panel.get("asset_id"), owner_id)
        await self._delete_asset(panel.get("thumbnail_asset_id"), owner_id)
        if remove_timeline_clip:
            await self._remove_clip_from_timeline(panel)
        await self.panels.delete(panel["id"], owner_id=owner_id)
        await self.storyboards.update(
            panel["storyboard_id"],
            {"panel_count": max(0, (await self.panels.count_project(panel["project_id"])))},
        )

    async def _delete_asset(self, asset_id: str | None, owner_id: str) -> None:
        if not asset_id:
            return
        asset = await self.assets.get(asset_id, owner_id=owner_id)
        if asset:
            with contextlib.suppress(Exception):
                await self.storage.delete(asset["storage_key"])
            await self.assets.delete(asset_id, owner_id=owner_id)

    async def _remove_clip_from_timeline(self, panel: dict[str, Any]) -> None:
        timeline = await self.timelines.by_project(panel["project_id"])
        if not timeline:
            return
        tracks = timeline.get("tracks", [])
        video = next((track for track in tracks if track.get("type") == "video"), None)
        if not video:
            return
        clips = [clip for clip in video.get("clips", []) if clip.get("panel_id") != panel["id"]]
        cursor = 0
        for index, clip in enumerate(clips):
            clip["start_frame"] = cursor
            overlap = min(
                int(clip.get("transition_out", {}).get("duration_frames", 0)),
                clip["duration_frames"] // 2,
            ) if index < len(clips) - 1 else 0
            cursor = cursor + clip["duration_frames"] - overlap
        video["clips"] = clips
        from app.schemas.timeline import TimelineTrack, compute_total_frames

        total = compute_total_frames([TimelineTrack.model_validate(track) for track in tracks])
        await self.timelines.col.update_one(
            {"project_id": oid(panel["project_id"])},
            {
                "$set": {
                    "tracks": tracks,
                    "total_frames": total,
                    "revision": timeline.get("revision", 1) + 1,
                    "updated_at": utcnow(),
                }
            },
        )


async def dispatch_detection(
    *, storyboard_id: str, project_id: str, owner_id: str
) -> dict[str, Any]:
    job_service = JobService()
    job = await job_service.create(
        kind="panel_detection",
        project_id=project_id,
        owner_id=owner_id,
        extra={"storyboard_id": storyboard_id},
    )
    from app.workers.dispatcher import submit_task

    await submit_task("panel_detection", {"job_id": job["id"]})
    return job
