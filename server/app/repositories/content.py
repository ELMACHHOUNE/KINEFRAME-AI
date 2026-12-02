from __future__ import annotations

from typing import Any

from app.repositories.base import BaseRepository, document_out
from app.utils import oid, utcnow


class AnalysisRepository(BaseRepository):
    collection_name = "analyses"

    async def find_cached(self, cache_key: str, panel_id: str | None = None) -> dict[str, Any] | None:
        query: dict[str, Any] = {"cache_key": cache_key}
        if panel_id:
            query["panel_id"] = oid(panel_id)
        return document_out(
            await self.col.find_one(query, sort=[("created_at", -1)])
        )

    async def create_analysis(
        self,
        *,
        project_id: str,
        panel_id: str,
        owner_id: str,
        cache_key: str,
        provider: str,
        model_id: str,
        prompt_version: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "project_id": oid(project_id),
                "panel_id": oid(panel_id),
                "owner_id": oid(owner_id),
                "cache_key": cache_key,
                "provider": provider,
                "model_id": model_id,
                "prompt_version": prompt_version,
                "result": result,
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def latest_for_panel(self, panel_id: str) -> dict[str, Any] | None:
        return document_out(
            await self.col.find_one({"panel_id": oid(panel_id)}, sort=[("created_at", -1)])
        )

    async def list_project(self, project_id: str) -> list[dict[str, Any]]:
        pipeline = [
            {"$match": {"project_id": oid(project_id)}},
            {"$sort": {"created_at": -1}},
            {
                "$group": {
                    "_id": "$panel_id",
                    "doc": {"$first": "$$ROOT"},
                }
            },
        ]
        cursor = await self.col.aggregate(pipeline)
        rows = await cursor.to_list(length=500)
        return [document_out(row["doc"]) for row in rows]


class TimelineRepository(BaseRepository):
    collection_name = "timelines"

    async def by_project(self, project_id: str) -> dict[str, Any] | None:
        return document_out(await self.col.find_one({"project_id": oid(project_id)}))

    async def create_timeline(self, doc: dict[str, Any]) -> dict[str, Any]:
        return await self.insert(doc)

    async def update_cas(
        self, project_id: str, expected_revision: int, patch: dict[str, Any]
    ) -> dict[str, Any] | None:
        patch = dict(patch)
        patch["revision"] = expected_revision + 1
        patch["updated_at"] = utcnow()
        result = await self.col.find_one_and_update(
            {"project_id": oid(project_id), "revision": expected_revision},
            {"$set": patch},
            return_document=True,
        )
        return document_out(result)

    async def replace_any(self, project_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        patch = dict(patch)
        patch["revision"] = patch.get("revision", 1) + 1
        patch["updated_at"] = utcnow()
        result = await self.col.find_one_and_update(
            {"project_id": oid(project_id)},
            {"$set": patch, "$setOnInsert": {"created_at": utcnow()}},
            upsert=True,
            return_document=True,
        )
        return document_out(result)


class TimelineVersionRepository(BaseRepository):
    collection_name = "timeline_versions"

    async def create_version(
        self, *, project_id: str, owner_id: str, version: int, timeline: dict, label: str = ""
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "project_id": oid(project_id),
                "owner_id": oid(owner_id),
                "version": version,
                "timeline": timeline,
                "label": label,
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def list_project(self, project_id: str) -> list[dict[str, Any]]:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("version", -1).limit(50)
        return [document_out(doc) for doc in await cursor.to_list(length=50)]


class RenderJobRepository(BaseRepository):
    collection_name = "render_jobs"

    async def create_job(self, doc: dict[str, Any]) -> dict[str, Any]:
        return await self.insert(doc)

    async def list_project(self, project_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("created_at", -1).limit(limit)
        return [document_out(doc) for doc in await cursor.to_list(length=limit)]

    async def list_owner(self, owner_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        cursor = self.col.find({"owner_id": oid(owner_id)}).sort("created_at", -1).limit(limit)
        return [document_out(doc) for doc in await cursor.to_list(length=limit)]

    async def active_count(self, owner_id: str) -> int:
        return await self.col.count_documents(
            {"owner_id": oid(owner_id), "status": {"$in": ["queued", "processing", "cancel_requested"]}}
        )

    async def by_idempotency(self, key: str) -> dict[str, Any] | None:
        return document_out(await self.col.find_one({"idempotency_key": key}))


class ExportRepository(BaseRepository):
    collection_name = "exports"

    async def create_export(self, doc: dict[str, Any]) -> dict[str, Any]:
        return await self.insert(doc)

    async def list_project(self, project_id: str) -> list[dict[str, Any]]:
        cursor = self.col.find({"project_id": oid(project_id)}).sort("created_at", -1)
        return [document_out(doc) for doc in await cursor.to_list(length=200)]

    async def list_owner(self, owner_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        cursor = self.col.find({"owner_id": oid(owner_id)}).sort("created_at", -1).limit(limit)
        return [document_out(doc) for doc in await cursor.to_list(length=limit)]


class NotificationRepository(BaseRepository):
    collection_name = "notifications"

    async def create(
        self,
        *,
        user_id: str,
        type: str,
        title: str,
        message: str,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "user_id": oid(user_id),
                "type": type,
                "title": title,
                "message": message,
                "project_id": oid(project_id) if project_id else None,
                "read": False,
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def list_user(self, user_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        cursor = self.col.find({"user_id": oid(user_id)}).sort("created_at", -1).limit(limit)
        return [document_out(doc) for doc in await cursor.to_list(length=limit)]

    async def unread_count(self, user_id: str) -> int:
        return await self.col.count_documents({"user_id": oid(user_id), "read": False})


class AuditRepository(BaseRepository):
    collection_name = "audit_logs"

    async def log(
        self,
        *,
        user_id: str | None,
        action: str,
        project_id: str | None = None,
        metadata: dict | None = None,
        ip: str | None = None,
    ) -> None:
        await self.col.insert_one(
            {
                "user_id": oid(user_id) if user_id else None,
                "project_id": oid(project_id) if project_id else None,
                "action": action,
                "metadata": metadata or {},
                "ip": ip,
                "created_at": utcnow(),
            }
        )


class AiUsageRepository(BaseRepository):
    collection_name = "ai_usage"

    async def record(
        self,
        *,
        user_id: str,
        project_id: str | None,
        provider: str,
        model_id: str,
        duration_seconds: float,
        success: bool,
        panel_id: str | None = None,
    ) -> None:
        await self.col.insert_one(
            {
                "user_id": oid(user_id),
                "project_id": oid(project_id) if project_id else None,
                "panel_id": oid(panel_id) if panel_id else None,
                "provider": provider,
                "model_id": model_id,
                "duration_seconds": duration_seconds,
                "success": success,
                "created_at": utcnow(),
            }
        )
