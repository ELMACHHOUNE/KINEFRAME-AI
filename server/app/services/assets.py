from __future__ import annotations

import contextlib
import hashlib
import subprocess
from typing import Any

from app.ai.preprocessing.image import (
    load_image,
    thumbnail_bytes,
)
from app.core.config import settings
from app.core.exceptions import ValidationError
from app.repositories.projects import AssetRepository
from app.storage import get_storage
from app.utils import new_id, safe_filename


class AssetService:
    def __init__(self) -> None:
        self.assets = AssetRepository()
        self.storage = get_storage()

    async def store_bytes(
        self,
        *,
        owner_id: str,
        project_id: str | None,
        kind: str,
        filename: str,
        data: bytes,
        content_type: str,
        width: int | None = None,
        height: int | None = None,
        duration_seconds: float | None = None,
        metadata: dict | None = None,
        key_suffix: str | None = None,
    ) -> dict[str, Any]:
        digest = hashlib.sha256(data).hexdigest()
        safe = safe_filename(filename)
        suffix = key_suffix or safe
        scope = f"users/{owner_id}/projects/{project_id}" if project_id else f"users/{owner_id}"
        key = f"{scope}/{kind}/{new_id()}/{suffix}"
        await self.storage.put_bytes(key, data, content_type)
        return await self.assets.create_asset(
            owner_id=owner_id,
            project_id=project_id,
            kind=kind,
            filename=safe,
            content_type=content_type,
            size_bytes=len(data),
            sha256=digest,
            storage_key=key,
            width=width,
            height=height,
            duration_seconds=duration_seconds,
            metadata=metadata,
        )

    async def store_image(
        self,
        *,
        owner_id: str,
        project_id: str,
        kind: str,
        filename: str,
        data: bytes,
        content_type: str,
        make_thumbnail: bool = True,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        loaded = load_image(data)
        asset = await self.store_bytes(
            owner_id=owner_id,
            project_id=project_id,
            kind=kind,
            filename=filename,
            data=data,
            content_type=content_type,
            width=loaded.width,
            height=loaded.height,
        )
        thumb_asset = None
        if make_thumbnail:
            thumb_data, tw, th = thumbnail_bytes(loaded.bgr)
            thumb_asset = await self.store_bytes(
                owner_id=owner_id,
                project_id=project_id,
                kind="thumbnail",
                filename=f"{filename}.thumb.jpg",
                data=thumb_data,
                content_type="image/jpeg",
                width=tw,
                height=th,
                metadata={"parent_asset_id": asset["id"]},
            )
        return asset, thumb_asset

    async def store_generated_image(
        self,
        *,
        owner_id: str,
        project_id: str,
        kind: str,
        filename: str,
        data: bytes,
        make_thumbnail: bool = True,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        return await self.store_image(
            owner_id=owner_id,
            project_id=project_id,
            kind=kind,
            filename=filename,
            data=data,
            content_type="image/png",
            make_thumbnail=make_thumbnail,
        )

    async def store_audio(
        self,
        *,
        owner_id: str,
        project_id: str,
        filename: str,
        data: bytes,
        content_type: str,
    ) -> dict[str, Any]:
        duration = ffprobe_duration(data)
        return await self.store_bytes(
            owner_id=owner_id,
            project_id=project_id,
            kind="audio",
            filename=filename,
            data=data,
            content_type=content_type,
            duration_seconds=duration,
        )


def ffprobe_duration(data: bytes) -> float | None:
    import os
    import tempfile

    handle, path = tempfile.mkstemp(suffix=".bin")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        result = subprocess.run(  # noqa: S603 - controlled args, no shell
            [
                settings.ffprobe_binary,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                path,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if result.returncode != 0:
            raise ValidationError("Could not read audio metadata")
        return round(float(result.stdout.strip() or 0), 3)
    except (ValueError, OSError) as exc:
        raise ValidationError("Unsupported audio file") from exc
    finally:
        with contextlib.suppress(OSError):
            os.unlink(path)
