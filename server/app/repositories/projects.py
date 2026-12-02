from __future__ import annotations

import re
from typing import Any

from app.repositories.base import BaseRepository, document_out
from app.utils import oid, utcnow


class ProjectRepository(BaseRepository):
    collection_name = "projects"

    async def create_project(
        self, owner_id: str, title: str, description: str, settings: dict[str, Any]
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "owner_id": oid(owner_id),
                "title": title,
                "description": description,
                "status": "draft",
                "cover_asset_id": None,
                "settings": settings,
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def list_project(
        self,
        *,
        owner_id: str,
        skip: int,
        limit: int,
        status: str | None = None,
        search: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {"owner_id": oid(owner_id)}
        if status:
            query["status"] = status
        if search:
            query["title"] = {"$regex": re.escape(search), "$options": "i"}
        total = await self.col.count_documents(query)
        cursor = self.col.find(query).sort("updated_at", -1).skip(skip).limit(limit)
        return [document_out(doc) for doc in await cursor.to_list(length=limit)], total


class AssetRepository(BaseRepository):
    collection_name = "assets"

    async def create_asset(
        self,
        *,
        owner_id: str,
        project_id: str | None,
        kind: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        sha256: str,
        storage_key: str,
        width: int | None = None,
        height: int | None = None,
        duration_seconds: float | None = None,
        metadata: dict | None = None,
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "owner_id": oid(owner_id),
                "project_id": oid(project_id) if project_id else None,
                "kind": kind,
                "filename": filename,
                "content_type": content_type,
                "size_bytes": size_bytes,
                "sha256": sha256,
                "storage_key": storage_key,
                "width": width,
                "height": height,
                "duration_seconds": duration_seconds,
                "metadata": metadata or {},
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def list_project(
        self, project_id: str, *, skip: int = 0, limit: int = 100, kind: str | None = None
    ) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {"project_id": oid(project_id)}
        if kind:
            query["kind"] = kind
        total = await self.col.count_documents(query)
        cursor = self.col.find(query).sort("created_at", -1).skip(skip).limit(limit)
        return [document_out(doc) for doc in await cursor.to_list(length=limit)], total

    async def project_storage_bytes(self, project_id: str) -> int:
        pipeline = [
            {"$match": {"project_id": oid(project_id)}},
            {"$group": {"_id": None, "total": {"$sum": "$size_bytes"}}},
        ]
        cursor = await self.col.aggregate(pipeline)
        result = await cursor.to_list(length=1)
        return int(result[0]["total"]) if result else 0

    async def user_storage_bytes(self, owner_id: str) -> int:
        pipeline = [
            {"$match": {"owner_id": oid(owner_id)}},
            {"$group": {"_id": None, "total": {"$sum": "$size_bytes"}}},
        ]
        cursor = await self.col.aggregate(pipeline)
        result = await cursor.to_list(length=1)
        return int(result[0]["total"]) if result else 0

    async def all_for_project(self, project_id: str) -> list[dict[str, Any]]:
        cursor = self.col.find({"project_id": oid(project_id)})
        return [document_out(doc) for doc in await cursor.to_list(length=1000)]


class StoryboardRepository(BaseRepository):
    collection_name = "storyboard_pages"

    async def create_page(
        self,
        *,
        project_id: str,
        owner_id: str,
        filename: str,
        asset_id: str,
        thumbnail_asset_id: str | None,
        width: int,
        height: int,
        content_type: str,
        page_number: int,
        mode: str,
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "project_id": oid(project_id),
                "owner_id": oid(owner_id),
                "filename": filename,
                "asset_id": oid(asset_id),
                "thumbnail_asset_id": oid(thumbnail_asset_id) if thumbnail_asset_id else None,
                "width": width,
                "height": height,
                "content_type": content_type,
                "page_number": page_number,
                "mode": mode,
                "status": "uploaded",
                "panel_count": 0,
                "detection_method": None,
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def list_project(self, project_id: str) -> list[dict[str, Any]]:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("page_number", 1)
        return [document_out(doc) for doc in await cursor.to_list(length=200)]

    async def next_page_number(self, project_id: str) -> int:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("page_number", -1).limit(1)
        docs = await cursor.to_list(length=1)
        return (docs[0]["page_number"] + 1) if docs else 1


class PanelRepository(BaseRepository):
    collection_name = "panels"

    async def create_panel(
        self,
        *,
        project_id: str,
        storyboard_id: str,
        owner_id: str,
        order: int,
        asset_id: str,
        thumbnail_asset_id: str | None,
        width: int,
        height: int,
        source_bbox: dict,
        confidence: float,
        detection_method: str,
        label: str = "",
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "project_id": oid(project_id),
                "storyboard_id": oid(storyboard_id),
                "owner_id": oid(owner_id),
                "order": order,
                "asset_id": oid(asset_id),
                "thumbnail_asset_id": oid(thumbnail_asset_id) if thumbnail_asset_id else None,
                "width": width,
                "height": height,
                "source_bbox": source_bbox,
                "confidence": confidence,
                "detection_method": detection_method,
                "label": label,
                "notes": "",
                "shot_id": None,
                "analysis_status": "pending",
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def list_project(self, project_id: str) -> list[dict[str, Any]]:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("order", 1)
        return [document_out(doc) for doc in await cursor.to_list(length=500)]

    async def list_storyboard(self, storyboard_id: str) -> list[dict[str, Any]]:
        cursor = self.col.find({"storyboard_id": oid(storyboard_id)}).sort("order", 1)
        return [document_out(doc) for doc in await cursor.to_list(length=500)]

    async def next_order(self, project_id: str) -> int:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("order", -1).limit(1)
        docs = await cursor.to_list(length=1)
        return (docs[0]["order"] + 1) if docs else 0

    async def set_orders(self, project_id: str, ordered_ids: list[str]) -> None:
        for index, panel_id in enumerate(ordered_ids):
            await self.col.update_one(
                {"_id": oid(panel_id), "project_id": oid(project_id)},
                {"$set": {"order": index, "updated_at": utcnow()}},
            )

    async def count_project(self, project_id: str) -> int:
        return await self.col.count_documents({"project_id": oid(project_id)})


class ShotRepository(BaseRepository):
    collection_name = "shots"

    async def list_project(self, project_id: str) -> list[dict[str, Any]]:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("order", 1)
        return [document_out(doc) for doc in await cursor.to_list(length=500)]

    async def by_panel(self, panel_id: str) -> dict[str, Any] | None:
        return document_out(await self.col.find_one({"panel_id": oid(panel_id)}))

    async def create_shot(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = dict(doc)
        payload["project_id"] = oid(payload.get("project_id"), field="project_id")
        payload["owner_id"] = oid(payload.get("owner_id"), field="owner_id")
        if payload.get("panel_id"):
            payload["panel_id"] = oid(payload["panel_id"], field="panel_id")
        if payload.get("panel_asset_id"):
            payload["panel_asset_id"] = oid(payload["panel_asset_id"], field="panel_asset_id")
        return await self.insert(payload)
