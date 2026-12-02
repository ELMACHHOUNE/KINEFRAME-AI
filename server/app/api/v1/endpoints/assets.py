from __future__ import annotations

import contextlib
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.v1.endpoints.render import content_disposition
from app.core.exceptions import NotFoundError, ValidationError
from app.dependencies import get_current_user, get_owned_project
from app.repositories.projects import AssetRepository
from app.schemas.auth import MessageOut
from app.schemas.render import AssetList, AssetOut
from app.services.assets import AssetService
from app.services.files import read_upload_limited, validate_audio_bytes
from app.storage import get_storage

router = APIRouter(tags=["assets"])
assets = AssetRepository()
service = AssetService()
storage = get_storage()


@router.post(
    "/projects/{project_id}/assets/upload",
    response_model=AssetOut,
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/projects/{project_id}/assets",
    response_model=AssetOut,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
async def upload_asset(
    project=Depends(get_owned_project),
    file: UploadFile = File(...),
    kind: Literal["image", "audio"] = Form("image"),
    user=Depends(get_current_user),
):
    data = await read_upload_limited(file)
    filename = (file.filename or "asset").replace("\\", "/").split("/")[-1]
    if kind == "audio":
        content_type = validate_audio_bytes(data, file.content_type)
        return await service.store_audio(
            owner_id=user["id"],
            project_id=project["id"],
            filename=filename,
            data=data,
            content_type=content_type,
        )
    if file.content_type and not file.content_type.startswith("image/"):
        raise ValidationError("Image assets must be image files")
    asset, _ = await service.store_image(
        owner_id=user["id"],
        project_id=project["id"],
        kind="image",
        filename=filename,
        data=data,
        content_type=file.content_type or "image/png",
    )
    return asset


@router.get("/assets/{asset_id}", response_model=AssetOut)
async def get_asset(asset_id: str, user=Depends(get_current_user)):
    asset = await assets.get(asset_id, owner_id=user["id"])
    if not asset:
        raise NotFoundError("Asset not found", code="asset_not_found")
    return asset


@router.get("/assets/{asset_id}/download")
async def download_asset(
    asset_id: str,
    inline: bool = Query(default=True),
    user=Depends(get_current_user),
):
    asset = await assets.get(asset_id, owner_id=user["id"])
    if not asset:
        raise NotFoundError("Asset not found", code="asset_not_found")
    return StreamingResponse(
        storage.iter_chunks(asset["storage_key"]),
        media_type=asset["content_type"] or "application/octet-stream",
        headers={
            "Content-Disposition": content_disposition(asset["filename"], inline=inline),
            "Cache-Control": "private, max-age=600",
            "Content-Length": str(asset["size_bytes"]),
        },
    )


@router.delete("/assets/{asset_id}", response_model=MessageOut)
async def delete_asset(asset_id: str, user=Depends(get_current_user)):
    asset = await assets.get(asset_id, owner_id=user["id"])
    if not asset:
        raise NotFoundError("Asset not found", code="asset_not_found")
    with contextlib.suppress(Exception):
        await storage.delete(asset["storage_key"])
    await assets.delete(asset_id, owner_id=user["id"])
    return MessageOut(message="Asset deleted")


@router.get("/projects/{project_id}/assets", response_model=AssetList)
@router.get(
    "/projects/{project_id}/assets/list",
    response_model=AssetList,
    include_in_schema=False,
)
async def list_assets(project=Depends(get_owned_project)):
    items, total = await assets.list_project(project["id"])
    return AssetList(items=items, total=total)
