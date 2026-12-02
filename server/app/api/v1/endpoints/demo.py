from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_current_user
from app.schemas.project import ProjectOut
from app.schemas.render import RenderCreate, RenderJobOut, RenderSettings
from app.services.demo import DemoService
from app.services.render import RenderService

router = APIRouter(tags=["demo"])
demo = DemoService()
render = RenderService()


@router.get("/demo/status")
async def demo_status(user=Depends(get_current_user)):
    project = await demo.find_demo(user["id"])
    return {
        "available": project is not None,
        "project_id": project["id"] if project else None,
        "message": "Demo project is ready" if project else "Demo project can be created",
    }


@router.post("/demo/project", response_model=ProjectOut)
async def create_demo_project(
    reset: bool = Query(default=False), user=Depends(get_current_user)
):
    return await demo.create_or_reset(user["id"], reset=reset)


@router.post("/demo/render", response_model=RenderJobOut)
async def render_demo(user=Depends(get_current_user)):
    project = await demo.create_or_reset(user["id"], reset=False)
    payload = RenderCreate(
        settings=RenderSettings(
            resolution="720p",
            fps=24,
            aspect_ratio="16:9",
            format="mp4",
            quality="standard",
        )
    )
    return await render.create_render(project["id"], user["id"], payload)
