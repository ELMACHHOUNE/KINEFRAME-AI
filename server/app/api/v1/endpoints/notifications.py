from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.exceptions import NotFoundError
from app.dependencies import get_current_user
from app.repositories.content import NotificationRepository
from app.schemas.auth import MessageOut
from app.schemas.system import NotificationList, NotificationOut
from app.utils import oid

router = APIRouter(tags=["notifications"])
repo = NotificationRepository()


@router.get("/notifications", response_model=NotificationList)
async def list_notifications(user=Depends(get_current_user)):
    items = await repo.list_user(user["id"])
    unread = await repo.unread_count(user["id"])
    return NotificationList(items=items, total=len(items), unread=unread)


@router.patch("/notifications/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: str, user=Depends(get_current_user)):
    updated = await repo.col.find_one_and_update(
        {"_id": oid(notification_id), "user_id": oid(user["id"])},
        {"$set": {"read": True}},
        return_document=True,
    )
    if not updated:
        raise NotFoundError("Notification not found", code="notification_not_found")
    from app.repositories.base import document_out

    return document_out(updated)


@router.post("/notifications/read-all", response_model=MessageOut)
async def mark_all_read(user=Depends(get_current_user)):
    result = await repo.col.update_many(
        {"user_id": oid(user["id"]), "read": False}, {"$set": {"read": True}}
    )
    return MessageOut(message=f"Marked {result.modified_count} notification(s) as read")
