from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse

from app.core.exceptions import NotFoundError
from app.dependencies import get_current_user, get_owned_project
from app.schemas.auth import MessageOut
from app.schemas.render import (
    ExportCreate,
    ExportList,
    ExportOut,
    RenderCreate,
    RenderJobList,
    RenderJobOut,
)
from app.services.exports import ExportService
from app.services.render import RenderService
from app.storage import get_storage

router = APIRouter(tags=["render", "exports"])
service = RenderService()
exports = ExportService()
storage = get_storage()


def content_disposition(filename: str, inline: bool = False) -> str:
    disposition = "inline" if inline else "attachment"
    fallback = filename.encode("ascii", "ignore").decode() or "download"
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"


@router.post(
    "/projects/{project_id}/render",
    response_model=RenderJobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_render(
    payload: RenderCreate | None = None,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    return await service.create_render(project["id"], user["id"], payload or RenderCreate())


@router.get("/projects/{project_id}/jobs", response_model=RenderJobList)
async def project_jobs(project=Depends(get_owned_project), user=Depends(get_current_user)):
    items = await service.list_project_jobs(project["id"], user["id"])
    return RenderJobList(items=items, total=len(items))


@router.get("/jobs", response_model=RenderJobList)
async def my_jobs(user=Depends(get_current_user)):
    items = await service.list_user_jobs(user["id"])
    return RenderJobList(items=items, total=len(items))


@router.get("/jobs/{job_id}", response_model=RenderJobOut)
@router.get("/render-jobs/{job_id}", response_model=RenderJobOut)
async def get_job(job_id: str, user=Depends(get_current_user)):
    return await service.jobs.get(job_id, user["id"])


@router.post("/jobs/{job_id}/cancel", response_model=RenderJobOut)
@router.post("/render-jobs/{job_id}/cancel", response_model=RenderJobOut)
async def cancel_job(job_id: str, user=Depends(get_current_user)):
    return await service.cancel(job_id, user["id"])


@router.post("/jobs/{job_id}/retry", response_model=RenderJobOut, status_code=202)
@router.post("/render-jobs/{job_id}/retry", response_model=RenderJobOut, status_code=202)
async def retry_job(job_id: str, user=Depends(get_current_user)):
    return await service.retry(job_id, user["id"])


@router.get("/projects/{project_id}/exports", response_model=ExportList)
async def project_exports(project=Depends(get_owned_project), user=Depends(get_current_user)):
    items = await exports.list_project(project["id"], user["id"])
    return ExportList(items=items, total=len(items))


@router.get("/exports", response_model=ExportList)
async def my_exports(user=Depends(get_current_user)):
    items = await exports.list_owner(user["id"])
    return ExportList(items=items, total=len(items))


@router.post(
    "/projects/{project_id}/exports",
    response_model=ExportOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_export(
    payload: ExportCreate,
    project=Depends(get_owned_project),
    user=Depends(get_current_user),
):
    return await exports.create(project["id"], user["id"], payload.kind)


@router.get("/exports/{export_id}", response_model=ExportOut)
async def get_export(export_id: str, user=Depends(get_current_user)):
    return await exports.get(export_id, user["id"])


@router.get("/exports/{export_id}/download")
async def download_export(
    export_id: str,
    inline: bool = Query(default=False),
    user=Depends(get_current_user),
):
    export = await exports.exports.get(export_id, owner_id=user["id"])
    if not export:
        raise NotFoundError("Export not found", code="export_not_found")
    asset = await exports.assets.get(export["asset_id"], owner_id=user["id"])
    if not asset:
        raise NotFoundError("Export file not found", code="asset_not_found")
    headers = {
        "Content-Disposition": content_disposition(export["filename"], inline=inline),
        "Cache-Control": "private, max-age=300",
    }
    return StreamingResponse(
        storage.iter_chunks(asset["storage_key"]),
        media_type=asset["content_type"] or "application/octet-stream",
        headers={**headers, "Content-Length": str(asset["size_bytes"])},
    )


@router.delete("/exports/{export_id}", response_model=MessageOut)
async def delete_export(export_id: str, user=Depends(get_current_user)):
    await exports.delete(export_id, user["id"])
    return MessageOut(message="Export deleted")

