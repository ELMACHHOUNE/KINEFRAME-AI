from __future__ import annotations

import asyncio
import threading
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger
from app.core.redis import redis_available
from app.workers.pipelines import TASKS, run_with_runtime

logger = get_logger(__name__)
_background_tasks: set[asyncio.Task] = set()
_threads: set[threading.Thread] = set()

QUEUE_BY_TASK = {
    "panel_detection": "image_processing",
    "analysis": "ai_analysis",
    "render": "video_rendering",
}


def _resolve_mode() -> str:
    if settings.task_mode in {"inline", "celery"}:
        return settings.task_mode
    return "celery" if redis_available() else "inline"


async def submit_task(name: str, kwargs: dict[str, Any]) -> str:
    if name not in TASKS:
        raise ValueError(f"Unknown task {name}")
    mode = _resolve_mode()
    if mode == "celery":
        from app.workers.celery_app import celery

        celery.send_task(
            f"kineframe.{name}", kwargs=kwargs, queue=QUEUE_BY_TASK.get(name, "default")
        )
        return "celery"
    try:
        loop = asyncio.get_running_loop()
        coroutine = run_with_runtime(TASKS[name], **kwargs)
        task = loop.create_task(coroutine)
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        return "inline"
    except RuntimeError:
        def runner() -> None:
            asyncio.run(run_with_runtime(TASKS[name], **kwargs))

        thread = threading.Thread(target=runner, daemon=True, name=f"kf-{name}")
        _threads.add(thread)
        thread.start()
        return "inline-thread"
