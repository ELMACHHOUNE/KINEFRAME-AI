from __future__ import annotations

from typing import Any, ClassVar

from bson import ObjectId

from app.core.database import get_db
from app.utils import oid, serialize, utcnow


def document_out(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if doc is None:
        return None
    result = dict(doc)
    if "_id" in result:
        result["id"] = str(result.pop("_id"))
    return serialize(result)


class BaseRepository:
    collection_name: ClassVar[str]

    @property
    def col(self):
        return get_db()[self.collection_name]

    async def insert(self, doc: dict[str, Any]) -> dict[str, Any]:
        doc = dict(doc)
        doc.setdefault("created_at", utcnow())
        doc.setdefault("updated_at", utcnow())
        result = await self.col.insert_one(doc)
        stored = await self.col.find_one({"_id": result.inserted_id})
        return document_out(stored) or {}

    async def get(self, doc_id: str | ObjectId, *, owner_id: str | None = None) -> dict[str, Any] | None:
        query: dict[str, Any] = {"_id": oid(doc_id)}
        if owner_id:
            query["owner_id"] = oid(owner_id)
        return document_out(await self.col.find_one(query))

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        return document_out(await self.col.find_one(query))

    async def find_many(
        self,
        query: dict[str, Any],
        *,
        skip: int = 0,
        limit: int = 50,
        sort: list[tuple[str, int]] | None = None,
    ) -> list[dict[str, Any]]:
        cursor = self.col.find(query)
        if sort:
            cursor = cursor.sort(sort)
        cursor = cursor.skip(skip).limit(limit)
        return [document_out(item) for item in await cursor.to_list(length=limit)]

    async def count(self, query: dict[str, Any]) -> int:
        return await self.col.count_documents(query)

    async def update(
        self, doc_id: str | ObjectId, patch: dict[str, Any], *, owner_id: str | None = None
    ) -> dict[str, Any] | None:
        query: dict[str, Any] = {"_id": oid(doc_id)}
        if owner_id:
            query["owner_id"] = oid(owner_id)
        patch = {k: v for k, v in patch.items() if v is not None}
        if not patch:
            return await self.get(doc_id, owner_id=owner_id)
        patch["updated_at"] = utcnow()
        result = await self.col.find_one_and_update(
            query, {"$set": patch}, return_document=True
        )
        return document_out(result)

    async def delete(self, doc_id: str | ObjectId, *, owner_id: str | None = None) -> bool:
        query: dict[str, Any] = {"_id": oid(doc_id)}
        if owner_id:
            query["owner_id"] = oid(owner_id)
        result = await self.col.delete_one(query)
        return result.deleted_count == 1

    async def delete_many(self, query: dict[str, Any]) -> int:
        result = await self.col.delete_many(query)
        return result.deleted_count
