from __future__ import annotations

import asyncio

from celery import Celery

from app.core.config import settings
from app.core.logging import configure_logging
from app.workers.pipelines import (
    run_analysis,
    run_panel_detection,
    run_render_job,
    run_with_runtime,
)

configure_logging(settings.log_level)

celery = Celery(
    "kineframe",
    broker=settings.broker_url,
    backend=settings.celery_result_backend or None,
)

celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="default",
    task_routes={
        "kineframe.panel_detection": {"queue": "image_processing"},
        "kineframe.analysis": {"queue": "ai_analysis"},
        "kineframe.render": {"queue": "video_rendering"},
    },
    broker_connection_retry_on_startup=True,
    task_time_limit=settings.render_timeout_seconds + 120,
    task_soft_time_limit=settings.render_timeout_seconds,
)


@celery.task(name="kineframe.panel_detection")
def panel_detection_task(job_id: str) -> None:
    asyncio.run(run_with_runtime(run_panel_detection, job_id=job_id))


@celery.task(name="kineframe.analysis")
def analysis_task(job_id: str) -> None:
    asyncio.run(run_with_runtime(run_analysis, job_id=job_id))


@celery.task(name="kineframe.render")
def render_task(job_id: str) -> None:
    asyncio.run(run_with_runtime(run_render_job, job_id=job_id))
