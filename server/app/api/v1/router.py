from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    analysis,
    assets,
    auth,
    demo,
    notifications,
    projects,
    render,
    storyboards,
    system,
    timeline,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(storyboards.router)
api_router.include_router(analysis.router)
api_router.include_router(timeline.router)
api_router.include_router(render.router)
api_router.include_router(assets.router)
api_router.include_router(notifications.router)
api_router.include_router(demo.router)
