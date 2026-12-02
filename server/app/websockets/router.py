from __future__ import annotations

import asyncio
import contextlib
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.exceptions import UnauthorizedError
from app.core.logging import get_logger
from app.dependencies import websocket_user
from app.repositories.projects import ProjectRepository
from app.services.events import channel_for_project, channel_for_user, subscribe, unsubscribe

logger = get_logger(__name__)
router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str | None = None, project_id: str | None = None):
    try:
        user = await websocket_user(websocket, token)
    except UnauthorizedError:
        await websocket.close(code=4401, reason="Unauthorized")
        return
    if project_id:
        project = await ProjectRepository().get(project_id, owner_id=user["id"])
        if not project:
            await websocket.close(code=4403, reason="Forbidden")
            return
    await websocket.accept()
    channels = [channel_for_user(user["id"])]
    if project_id:
        channels.append(channel_for_project(project_id))
    queues = []
    for channel in channels:
        queues.append(await subscribe(channel))
    await websocket.send_text(json.dumps({"event": "connected", "user_id": user["id"]}))

    async def forward(queue: asyncio.Queue) -> None:
        while True:
            event = await queue.get()
            await websocket.send_text(json.dumps(event, default=str))

    async def receive() -> None:
        while True:
            text = await websocket.receive_text()
            if text == "ping":
                await websocket.send_text(json.dumps({"event": "pong"}))

    tasks = [asyncio.create_task(forward(queue)) for queue in queues]
    tasks.append(asyncio.create_task(receive()))
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
    except WebSocketDisconnect:
        pass
    finally:
        for channel, queue in zip(channels, queues, strict=False):
            await unsubscribe(channel, queue)
