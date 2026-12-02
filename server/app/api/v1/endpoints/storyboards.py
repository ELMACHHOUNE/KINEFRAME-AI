from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.core.exceptions import ValidationError
from app.dependencies import get_current_user, get_owned_project
from app.schemas.auth import MessageOut
from app.schemas.storyboard import (
    DetectionResult,
    PanelCreateManual,
    PanelList,
    PanelOut,
    PanelReorderIn,
    PanelUpdate,
    ReadingOrderIn,
    StoryboardList,
    StoryboardOut,
    UploadBatch,
)
from app.services.files import read_upload_limited
from app.services.jobs import JobService
from app.services.storyboards import StoryboardService
from app.workers.dispatcher import submit_task

router = APIRouter(tags=["storyboards"])
service = StoryboardService()
jobs = JobService()


async def dispatch_detection(storyboard_id: str, owner_id: str) -> str:
    job = await jobs.create(
        kind="panel_detection",
        project_id=(await service.get_page(storyboard_id, owner_id))["project_id"],
        owner_id=owner_id,
        extra={"storyboard_id": storyboard_id},
    )
    await submit_task("panel_detection", {"job_id": job["id"]})
    return job["id"]


@router.get("/projects/{project_id}/storyboards", response_model=StoryboardList)
async def list_storyboards(project=Depends(get_owned_project), user=Depends(get_current_user)):
    items = await service.list_pages(project["id"], user["id"])
    return StoryboardList(items=items, total=len(items))


@router.post(
    "/projects/{project_id}/storyboards/upload",
    response_model=UploadBatch,
    status_code=status.HTTP_201_CREATED,
)
async def upload_storyboard(
    project=Depends(get_owned_project),
    files: list[UploadFile] = File(...),
    mode: Literal["multi", "single"] = Form("multi"),
    auto_detect: bool = Form(True),
    user=Depends(get_current_user),
):
    if not files:
        raise ValidationError("At least one file is required", code="no_files")
    if len(files) > 20:
        raise ValidationError("At most 20 files can be uploaded at once")
    created: list[dict] = []
    job_ids: list[str] = []
    for upload in files:
        data = await read_upload_limited(upload)
        filename = (upload.filename or "storyboard").replace("\\", "/").split("/")[-1]
        pages = await service.upload(
            project_id=project["id"],
            owner_id=user["id"],
            filename=filename,
            data=data,
            content_type=upload.content_type or "",
            mode=mode,
        )
        created.extend(pages)
        if auto_detect:
            for page in pages:
                job_ids.append(await dispatch_detection(page["id"], user["id"]))
    return UploadBatch(
        items=created,
        job_ids=job_ids,
        message=f"Uploaded {len(created)} storyboard page(s)",
    )


@router.post(
    "/storyboards/{storyboard_id}/detect",
    response_model=DetectionResult,
    status_code=status.HTTP_202_ACCEPTED,
)
@router.post(
    "/storyboards/{storyboard_id}/detect-panels",
    response_model=DetectionResult,
    status_code=status.HTTP_202_ACCEPTED,
    include_in_schema=False,
)
async def detect_storyboard(storyboard_id: str, user=Depends(get_current_user)):
    page = await service.get_page(storyboard_id, user["id"])
    job_id = await dispatch_detection(storyboard_id, user["id"])
    return DetectionResult(
        storyboard_id=storyboard_id,
        job_id=job_id,
        panel_count=page.get("panel_count", 0),
        message="Panel detection queued",
    )


@router.delete("/storyboards/{storyboard_id}", response_model=MessageOut)
async def delete_storyboard(storyboard_id: str, user=Depends(get_current_user)):
    await service.delete_page(storyboard_id, user["id"])
    return MessageOut(message="Storyboard page deleted")


@router.get("/storyboards/{storyboard_id}/panels", response_model=PanelList)
async def list_storyboard_panels(storyboard_id: str, user=Depends(get_current_user)):
    items = await service.list_panels(storyboard_id, user["id"])
    return PanelList(items=items, total=len(items))


@router.post(
    "/storyboards/{storyboard_id}/panels",
    response_model=PanelOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_manual_panel(
    storyboard_id: str,
    payload: PanelCreateManual,
    user=Depends(get_current_user),
):
    panel = await service.add_manual_panel(
        storyboard_id=storyboard_id,
        owner_id=user["id"],
        x=payload.x,
        y=payload.y,
        width=payload.width,
        height=payload.height,
    )
    return panel


@router.get("/projects/{project_id}/panels", response_model=PanelList)
async def project_panels(project=Depends(get_owned_project), user=Depends(get_current_user)):
    items = await service.project_panels(project["id"], user["id"])
    return PanelList(items=items, total=len(items))


@router.patch("/panels/{panel_id}", response_model=PanelOut)
async def update_panel(panel_id: str, payload: PanelUpdate, user=Depends(get_current_user)):
    return await service.update_panel(panel_id, user["id"], payload.label, payload.notes)


@router.delete("/panels/{panel_id}", response_model=MessageOut)
async def delete_panel(panel_id: str, user=Depends(get_current_user)):
    await service.delete_panel(panel_id, user["id"])
    return MessageOut(message="Panel deleted")


@router.put("/projects/{project_id}/panels/reorder", response_model=PanelList)
async def reorder_panels(
    payload: PanelReorderIn,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    items = await service.reorder(project["id"], user["id"], payload.panel_ids)
    return PanelList(items=items, total=len(items))


@router.post("/projects/{project_id}/panels/reading-order", response_model=PanelList)
async def apply_reading_order(
    payload: ReadingOrderIn,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    items = await service.apply_reading_order(project["id"], user["id"], payload.direction)
    return PanelList(items=items, total=len(items))


@router.get("/storyboards/{storyboard_id}", response_model=StoryboardOut)
async def get_storyboard(storyboard_id: str, user=Depends(get_current_user)):
    return await service.get_page(storyboard_id, user["id"])
