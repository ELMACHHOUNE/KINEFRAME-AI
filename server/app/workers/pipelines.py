from __future__ import annotations

import asyncio
from typing import Any

from app.core.database import database, connect_database, disconnect_database
from app.core.logging import get_logger
from app.core.redis import init_redis
from app.services.analysis import AnalysisService
from app.services.jobs import JobService
from app.services.render import run_render_job
from app.services.storyboards import StoryboardService
from app.storage import init_storage
from app.utils import utcnow

logger = get_logger(__name__)


async def _progress_callback(job_id: str, stage: str, value: float, message: str) -> None:
    await JobService().update_progress(
        job_id, stage=stage, progress=value, message=message, status="processing"
    )


async def run_panel_detection(job_id: str) -> None:
    jobs = JobService()
    job = await jobs.jobs.get(job_id)
    if not job:
        return
    if job.get("status") == "cancel_requested":
        await jobs.acknowledge_cancel(job_id)
        return
    await jobs.set_status(
        job_id, "processing", stage="detecting", message="Detecting storyboard panels"
    )
    try:
        storyboard_id = job.get("storyboard_id")
        if not storyboard_id:
            raise ValueError("Job is missing storyboard_id")
        count = await StoryboardService().detect(
            storyboard_id=storyboard_id,
            owner_id=job["owner_id"],
            job_id=job_id,
            progress_cb=lambda stage, value, message: _progress_callback(
                job_id, stage, value, message
            ),
        )
        await jobs.jobs.update(
            job_id,
            {
                "status": "completed",
                "stage": "completed",
                "progress": 100,
                "message": f"Detected {count} panels",
                "completed_at": utcnow(),
            },
        )
        current = await jobs.jobs.get(job_id)
        if current:
            await jobs._publish(current)
    except Exception as exc:  # noqa: BLE001
        current = await jobs.jobs.get(job_id)
        if current and current.get("status") == "cancel_requested":
            await jobs.acknowledge_cancel(job_id)
        else:
            await jobs.set_status(
                job_id, "failed", stage="failed", message="Panel detection failed", error=str(exc)[:1000]
            )
        logger.exception("panel_detection_failed", extra={"event": "panel_detection_failed"})


async def run_analysis(job_id: str) -> None:
    jobs = JobService()
    job = await jobs.jobs.get(job_id)
    if not job:
        return
    if job.get("status") == "cancel_requested":
        await jobs.acknowledge_cancel(job_id)
        return
    await jobs.set_status(job_id, "processing", stage="analysis", message="Analyzing storyboard")
    try:
        count = await AnalysisService().analyze_panels(
            project_id=job["project_id"],
            owner_id=job["owner_id"],
            panel_ids=job.get("panel_ids"),
            provider_id=job.get("provider_id"),
            force=bool(job.get("force")),
            consent_remote=bool(job.get("consent_remote")),
            job_id=job_id,
            progress_cb=lambda stage, value, message: _progress_callback(
                job_id, stage, value, message
            ),
        )
        await jobs.jobs.update(
            job_id,
            {
                "status": "completed",
                "stage": "completed",
                "progress": 100,
                "message": f"Analyzed {count} panels",
                "completed_at": utcnow(),
            },
        )
        current = await jobs.jobs.get(job_id)
        if current:
            await jobs._publish(current)
    except Exception as exc:  # noqa: BLE001
        current = await jobs.jobs.get(job_id)
        if current and current.get("status") == "cancel_requested":
            await jobs.acknowledge_cancel(job_id)
        else:
            await jobs.set_status(
                job_id, "failed", stage="failed", message="Analysis failed", error=str(exc)[:1000]
            )
        logger.exception("analysis_failed", extra={"event": "analysis_failed"})


async def run_with_runtime(func, **kwargs: Any) -> None:
    owns_db = database is None
    if owns_db:
        await connect_database()
    try:
        await init_redis()
        await init_storage()
        await func(**kwargs)
    finally:
        if owns_db:
            from app.core.redis import close_redis

            await close_redis()
            await disconnect_database()


TASKS = {
    "panel_detection": run_panel_detection,
    "analysis": run_analysis,
    "render": run_render_job,
}
