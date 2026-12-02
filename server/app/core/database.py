from __future__ import annotations

from typing import Any

from pymongo import ASCENDING, DESCENDING, TEXT, IndexModel
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.asynchronous.mongo_client import AsyncMongoClient

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)
client: AsyncMongoClient | None = None
database: AsyncDatabase | None = None


def get_client() -> AsyncMongoClient:
    if client is None:
        raise RuntimeError("MongoDB client is not initialized")
    return client


def get_db() -> AsyncDatabase:
    if database is None:
        raise RuntimeError("MongoDB is not initialized")
    return database


async def connect_database() -> None:
    global client, database
    client = AsyncMongoClient(settings.mongodb_url, tz_aware=True, serverSelectionTimeoutMS=5000)
    database = client[settings.mongodb_database]
    await client.admin.command("ping")
    await ensure_indexes()
    logger.info("mongodb_connected", extra={"event": "mongodb_connected"})


async def disconnect_database() -> None:
    global client, database
    if client is not None:
        await client.close()
    client = None
    database = None


async def ensure_indexes() -> None:
    db = get_db()
    await db.users.create_indexes(
        [
            IndexModel([("email", ASCENDING)], unique=True, name="uniq_email"),
            IndexModel([("created_at", DESCENDING)], name="users_created"),
        ]
    )
    await db.refresh_tokens.create_indexes(
        [
            IndexModel([("token_hash", ASCENDING)], unique=True, name="uniq_refresh_hash"),
            IndexModel([("user_id", ASCENDING), ("revoked_at", ASCENDING)], name="refresh_user"),
            IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0, name="refresh_ttl"),
        ]
    )
    await db.password_reset_tokens.create_indexes(
        [
            IndexModel([("token_hash", ASCENDING)], unique=True, name="uniq_reset_hash"),
            IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0, name="reset_ttl"),
        ]
    )
    await db.projects.create_indexes(
        [
            IndexModel([("owner_id", ASCENDING), ("updated_at", DESCENDING)], name="projects_owner"),
            IndexModel([("owner_id", ASCENDING), ("status", ASCENDING)], name="projects_status"),
            IndexModel([("title", TEXT), ("description", TEXT)], name="projects_text"),
        ]
    )
    await db.storyboard_pages.create_indexes(
        [
            IndexModel(
                [("project_id", ASCENDING), ("page_number", ASCENDING)], name="storyboard_page_order"
            ),
            IndexModel([("owner_id", ASCENDING)], name="storyboard_owner"),
        ]
    )
    await db.assets.create_indexes(
        [
            IndexModel([("project_id", ASCENDING), ("kind", ASCENDING)], name="assets_project_kind"),
            IndexModel([("owner_id", ASCENDING)], name="assets_owner"),
            IndexModel([("sha256", ASCENDING)], name="assets_hash"),
        ]
    )
    await db.panels.create_indexes(
        [
            IndexModel([("project_id", ASCENDING), ("order", ASCENDING)], name="panels_order"),
            IndexModel([("storyboard_id", ASCENDING), ("order", ASCENDING)], name="panels_storyboard"),
            IndexModel([("owner_id", ASCENDING)], name="panels_owner"),
        ]
    )
    await db.scenes.create_indexes([IndexModel([("project_id", ASCENDING), ("order", ASCENDING)])])
    await db.shots.create_indexes(
        [
            IndexModel([("project_id", ASCENDING), ("order", ASCENDING)], name="shots_order"),
            IndexModel([("panel_id", ASCENDING)], name="shots_panel"),
        ]
    )
    await db.analyses.create_indexes(
        [
            IndexModel(
                [("project_id", ASCENDING), ("panel_id", ASCENDING), ("cache_key", ASCENDING)],
                name="analyses_lookup",
            ),
            IndexModel([("panel_id", ASCENDING), ("created_at", DESCENDING)], name="analyses_panel"),
        ]
    )
    await db.timelines.create_indexes(
        [IndexModel([("project_id", ASCENDING)], unique=True, name="uniq_project_timeline")]
    )
    await db.timeline_versions.create_indexes(
        [
            IndexModel(
                [("project_id", ASCENDING), ("version", DESCENDING)], name="timeline_versions"
            )
        ]
    )
    job_indexes = await db.render_jobs.index_information()
    idempotency_index = job_indexes.get("uniq_job_idempotency")
    if idempotency_index and not idempotency_index.get("partialFilterExpression"):
        await db.render_jobs.drop_index("uniq_job_idempotency")
    await db.render_jobs.create_indexes(
        [
            IndexModel([("project_id", ASCENDING), ("created_at", DESCENDING)], name="jobs_project"),
            IndexModel([("owner_id", ASCENDING), ("status", ASCENDING)], name="jobs_owner_status"),
            IndexModel(
                [("idempotency_key", ASCENDING)],
                unique=True,
                partialFilterExpression={"idempotency_key": {"$type": "string"}},
                name="uniq_job_idempotency",
            ),
        ]
    )
    await db.exports.create_indexes(
        [
            IndexModel([("project_id", ASCENDING), ("created_at", DESCENDING)], name="exports_project"),
            IndexModel([("owner_id", ASCENDING)], name="exports_owner"),
        ]
    )
    await db.notifications.create_indexes(
        [IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="notifications_user")]
    )
    await db.audit_logs.create_indexes(
        [
            IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)]),
            IndexModel([("project_id", ASCENDING), ("created_at", DESCENDING)]),
        ]
    )
    await db.ai_usage.create_indexes(
        [IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="ai_usage_user")]
    )
    logger.info("mongodb_indexes_ready", extra={"event": "mongodb_indexes_ready"})


async def ping_database() -> bool:
    try:
        client = get_client()
        await client.admin.command("ping")
        return True
    except Exception:  # noqa: BLE001
        return False


async def health_counts() -> dict[str, Any]:
    db = get_db()
    return {
        "users": await db.users.count_documents({}),
        "projects": await db.projects.count_documents({}),
        "panels": await db.panels.count_documents({}),
        "render_jobs": await db.render_jobs.count_documents({}),
    }
