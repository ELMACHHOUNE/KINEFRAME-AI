from __future__ import annotations

import asyncio
import contextlib
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, RenderError
from app.core.logging import get_logger
from app.repositories.content import RenderJobRepository
from app.repositories.projects import AssetRepository, ProjectRepository
from app.rendering.renderer import (
    RenderOptions,
    cleanup_temp,
    render_timeline,
)
from app.schemas.render import RenderCreate
from app.schemas.timeline import Timeline, TimelineClip
from app.services.events import channel_for_project, channel_for_user, publish
from app.services.jobs import JobService
from app.storage import get_storage
from app.utils import oid, utcnow

logger = get_logger(__name__)


class RenderService:
    def __init__(self) -> None:
        self.jobs = JobService()
        self.job_repo = RenderJobRepository()
        self.projects = ProjectRepository()
        self.assets = AssetRepository()
        self.storage = get_storage()

    async def create_render(
        self, project_id: str, owner_id: str, payload: RenderCreate
    ) -> dict[str, Any]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        from app.repositories.content import TimelineRepository

        timeline = await TimelineRepository().by_project(project_id)
        if not timeline or not timeline.get("total_frames"):
            raise NotFoundError("Generate a timeline before rendering", code="timeline_not_found")
        total_frames = int(timeline["total_frames"])
        fps = int(payload.settings.fps)
        duration = total_frames / fps
        if duration > settings.max_render_duration_seconds:
            raise ConflictError(
                f"Timeline exceeds the maximum render duration of {settings.max_render_duration_seconds}s",
                code="render_too_long",
            )
        active = await self.job_repo.active_count(owner_id)
        if active >= settings.max_render_quota_per_user:
            raise ConflictError(
                "Too many active render jobs. Wait for a render to finish.",
                code="render_quota_exceeded",
            )
        key = payload.idempotency_key
        if not key:
            key = f"render:{project_id}:{timeline.get('revision')}:{uuid_like()}"
        job = await self.jobs.create(
            kind="rendering",
            project_id=project_id,
            owner_id=owner_id,
            settings=payload.settings.model_dump(mode="json"),
            idempotency_key=key,
            extra={
                "timeline_snapshot": timeline,
                "render_settings": payload.settings.model_dump(mode="json"),
                "project_title": project.get("title", "Untitled"),
            },
        )
        if job.get("status") == "queued":
            from app.workers.dispatcher import submit_task

            await submit_task("render", {"job_id": job["id"]})
        return job

    async def list_project_jobs(self, project_id: str, owner_id: str) -> list[dict[str, Any]]:
        return await self.jobs.list_project(project_id, owner_id)

    async def list_user_jobs(self, owner_id: str) -> list[dict[str, Any]]:
        return await self.jobs.list_owner(owner_id)

    async def cancel(self, job_id: str, owner_id: str) -> dict[str, Any]:
        return await self.jobs.request_cancel(job_id, owner_id)

    async def retry(self, job_id: str, owner_id: str) -> dict[str, Any]:
        job = await self.jobs.retry(job_id, owner_id)
        from app.workers.dispatcher import submit_task

        await submit_task("render", {"job_id": job["id"]})
        return job


def uuid_like() -> str:
    import uuid

    return uuid.uuid4().hex


async def run_render_job(job_id: str) -> None:
    job_service = JobService()
    job = await job_service.jobs.get(job_id)
    if not job:
        return
    if job.get("status") == "cancel_requested":
        await job_service.acknowledge_cancel(job_id)
        return
    await job_service.set_status(job_id, "processing", stage="loading", message="Loading timeline snapshot")
    loop = asyncio.get_running_loop()
    cancel_event = threading.Event()
    polling = True

    async def poll_cancel() -> None:
        while polling:
            current = await job_service.jobs.get(job_id)
            if not current or current.get("status") in {"cancel_requested", "cancelled"}:
                cancel_event.set()
                return
            await asyncio.sleep(0.75)

    poll_task = asyncio.create_task(poll_cancel())
    temp_dir = Path(tempfile.mkdtemp(prefix="kineframe_render_"))
    try:
        snapshot = job.get("timeline_snapshot")
        if not snapshot:
            raise RenderError("Render job has no timeline snapshot")
        timeline = Timeline.model_validate(snapshot)
        render_settings = job.get("render_settings") or job.get("settings") or {}
        options = RenderOptions(
            resolution=render_settings.get("resolution", "1080p"),
            fps=int(render_settings.get("fps", timeline.fps)),
            aspect_ratio=render_settings.get("aspect_ratio", timeline.aspect_ratio),
            format=render_settings.get("format", "mp4"),
            quality=render_settings.get("quality", "standard"),
            background_color=render_settings.get("background_color", "#000000"),
            include_audio=bool(render_settings.get("include_audio", True)),
            burn_captions=bool(render_settings.get("burn_captions", False)),
        )
        asset_ids: set[str] = set()
        for track in timeline.tracks:
            for clip in track.clips:
                if clip.asset_id:
                    asset_ids.add(clip.asset_id)
        asset_docs: dict[str, Any] = {}
        for asset_id in asset_ids:
            asset = await AssetRepository().get(asset_id, owner_id=job["owner_id"])
            if asset:
                asset_docs[asset_id] = asset
        progress_future: set[asyncio.Future] = set()

        def progress(stage: str, value: float, message: str) -> None:
            future = asyncio.run_coroutine_threadsafe(
                job_service.update_progress(
                    job_id,
                    stage=stage,
                    progress=value,
                    message=message,
                    status="processing",
                ),
                loop,
            )
            progress_future.add(future)
            future.add_done_callback(lambda item: progress_future.discard(item))

        result = await asyncio.to_thread(
            render_timeline,
            timeline=timeline,
            assets=asset_docs,
            storage=StorageSyncProxy(get_storage()),
            options=options,
            progress=progress,
            cancel_event=cancel_event,
            workdir=temp_dir,
        )
        current_job = await job_service.jobs.get(job_id)
        if cancel_event.is_set() or (
            current_job and current_job.get("status") == "cancel_requested"
        ):
            await job_service.acknowledge_cancel(job_id)
            return
        await job_service.update_progress(
            job_id, stage="uploading", progress=98, message="Uploading animatic", status="processing"
        )
        data = result.path.read_bytes()
        from app.services.assets import AssetService

        asset_service = AssetService()
        content_type = "video/webm" if options.format == "webm" else "video/mp4"
        export_asset = await asset_service.store_bytes(
            owner_id=job["owner_id"],
            project_id=job["project_id"],
            kind="export",
            filename=f"animatic-{job_id[:8]}.{options.format}",
            data=data,
            content_type=content_type,
            width=result.width,
            height=result.height,
            duration_seconds=result.duration_seconds,
            metadata={
                "render_job_id": job_id,
                "fps": result.fps,
                "codec": result.summary.get("video_codec"),
            },
        )
        thumb_asset = None
        if result.thumbnail_path and result.thumbnail_path.exists():
            thumb_asset = await asset_service.store_bytes(
                owner_id=job["owner_id"],
                project_id=job["project_id"],
                kind="thumbnail",
                filename=f"animatic-{job_id[:8]}.jpg",
                data=result.thumbnail_path.read_bytes(),
                content_type="image/jpeg",
                metadata={"render_job_id": job_id},
            )
        from app.repositories.content import ExportRepository

        export = await ExportRepository().create_export(
            {
                "project_id": oid(job["project_id"]),
                "owner_id": oid(job["owner_id"]),
                "render_job_id": oid(job_id),
                "asset_id": oid(export_asset["id"]),
                "thumbnail_asset_id": oid(thumb_asset["id"]) if thumb_asset else None,
                "kind": options.format,
                "filename": export_asset["filename"],
                "size_bytes": export_asset["size_bytes"],
                "duration_seconds": result.duration_seconds,
                "width": result.width,
                "height": result.height,
                "fps": result.fps,
                "metadata": result.summary,
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )
        await job_service.jobs.update(
            job_id,
            {
                "status": "completed",
                "stage": "completed",
                "progress": 100,
                "message": "Render completed",
                "result_export_id": oid(export["id"]),
                "completed_at": utcnow(),
                "updated_at": utcnow(),
            },
        )
        completed = await job_service.jobs.get(job_id)
        if completed:
            await job_service._publish(completed)
        await ProjectRepository().update(
            job["project_id"], {"status": "ready"}, owner_id=job["owner_id"]
        )
        await notify(
            job["owner_id"],
            "render_completed",
            "Animatic ready",
            f"Your render for {job.get('project_title', 'your project')} is ready to download.",
            job["project_id"],
        )
        await publish(
            channel_for_project(job["project_id"]),
            {
                "event": "render.completed",
                "job_id": job_id,
                "project_id": job["project_id"],
                "export_id": export["id"],
                "timestamp": utcnow().isoformat(),
            },
        )
        await publish(
            channel_for_user(job["owner_id"]),
            {
                "event": "render.completed",
                "job_id": job_id,
                "project_id": job["project_id"],
                "export_id": export["id"],
                "timestamp": utcnow().isoformat(),
            },
        )
    except RenderError as exc:
        current = await job_service.jobs.get(job_id)
        if exc.code == "render_cancelled" or (current and current.get("status") == "cancel_requested"):
            await job_service.acknowledge_cancel(job_id)
        else:
            await job_service.set_status(
                job_id, "failed", stage="failed", message="Render failed", error=exc.message
            )
            await notify(
                job["owner_id"],
                "render_failed",
                "Render failed",
                exc.message[:500],
                job["project_id"],
            )
        logger.exception("render_failed", extra={"event": "render_failed", "job_id": job_id})
    except Exception as exc:  # noqa: BLE001
        await job_service.set_status(
            job_id, "failed", stage="failed", message="Render failed", error=str(exc)[:1000]
        )
        await notify(
            job["owner_id"], "render_failed", "Render failed", str(exc)[:500], job["project_id"]
        )
        logger.exception("render_failed", extra={"event": "render_failed", "job_id": job_id})
    finally:
        polling = False
        poll_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poll_task
        cleanup_temp(temp_dir)


class StorageSyncProxy:
    def __init__(self, storage) -> None:
        self.storage = storage

    def read_bytes(self, key: str) -> Any:
        import asyncio

        return asyncio.run(self.storage.read_bytes(key))


async def notify(
    user_id: str, type: str, title: str, message: str, project_id: str | None = None
) -> None:
    from app.repositories.content import NotificationRepository

    await NotificationRepository().create(
        user_id=user_id,
        type=type,
        title=title,
        message=message,
        project_id=project_id,
    )
