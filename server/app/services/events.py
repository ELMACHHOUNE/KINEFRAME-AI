from __future__ import annotations

import asyncio
import json
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger
from app.core.redis import get_redis, redis_available

logger = get_logger(__name__)

_loop: asyncio.AbstractEventLoop | None = None
_subscribers: dict[str, set[asyncio.Queue]] = {}
_listener_task: asyncio.Task | None = None


def set_main_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


def channel_for_user(user_id: str) -> str:
    return f"user:{user_id}"


def channel_for_project(project_id: str) -> str:
    return f"project:{project_id}"


def _deliver_local(channel: str, event: dict[str, Any]) -> None:
    for queue in list(_subscribers.get(channel, set())):
        try:
            queue.put_nowait(event)
        except Exception:  # noqa: BLE001
            pass


async def publish(channel: str, event: dict[str, Any]) -> None:
    payload = json.dumps(event, default=str)
    if redis_available() and get_redis() is not None:
        try:
            await get_redis().publish(f"kf:events:{channel}", payload)
        except Exception:  # noqa: BLE001
            logger.warning("event_publish_failed", extra={"event": "event_publish_failed"})
    _deliver_local(channel, event)


def publish_sync(channel: str, event: dict[str, Any]) -> None:
    """Publish from a worker thread/process."""
    payload = json.dumps(event, default=str)
    published = False
    if redis_available():
        try:
            import redis as sync_redis

            client = sync_redis.Redis.from_url(settings.redis_url, socket_timeout=2)
            client.publish(f"kf:events:{channel}", payload)
            client.close()
            published = True
        except Exception:  # noqa: BLE001
            pass
    if _loop is not None and _loop.is_running():
        try:
            asyncio.run_coroutine_threadsafe(_deliver_local_async(channel, event), _loop)
        except Exception:  # noqa: BLE001
            pass
    elif not published:
        _deliver_local(channel, event)


async def _deliver_local_async(channel: str, event: dict[str, Any]) -> None:
    _deliver_local(channel, event)


async def start_listener() -> None:
    global _listener_task
    if not redis_available() or get_redis() is None:
        return
    _listener_task = asyncio.create_task(_listen())


async def _listen() -> None:
    redis = get_redis()
    if redis is None:
        return
    pubsub = redis.pubsub()
    await pubsub.psubscribe("kf:events:*")
    try:
        async for message in pubsub.listen():
            if message.get("type") != "pmessage":
                continue
            channel = str(message["channel"]).removeprefix("kf:events:")
            try:
                event = json.loads(message["data"])
            except (TypeError, ValueError):
                continue
            _deliver_local(channel, event)
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001
        logger.warning("event_listener_stopped", extra={"event": "event_listener_stopped"})
    finally:
        await pubsub.aclose()


async def stop_listener() -> None:
    global _listener_task
    if _listener_task:
        _listener_task.cancel()
        try:
            await _listener_task
        except asyncio.CancelledError:
            pass
        _listener_task = None


async def subscribe(channel: str) -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.setdefault(channel, set()).add(queue)
    return queue


async def unsubscribe(channel: str, queue: asyncio.Queue) -> None:
    _subscribers.get(channel, set()).discard(queue)


def emit_job_progress(
    *,
    job_id: str,
    project_id: str,
    owner_id: str,
    stage: str,
    progress: float,
    message: str,
    status: str | None = None,
) -> None:
    from app.utils import utcnow

    event = {
        "event": "job.progress",
        "job_id": job_id,
        "project_id": project_id,
        "stage": stage,
        "progress": round(max(0.0, min(100.0, progress)), 2),
        "message": message,
        "status": status,
        "timestamp": utcnow().isoformat(),
    }
    publish_sync(channel_for_user(owner_id), event)
    publish_sync(channel_for_project(project_id), event)
