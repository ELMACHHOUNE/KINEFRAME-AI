from __future__ import annotations

from typing import Any

from app.core.exceptions import ConflictError, NotFoundError
from app.repositories.content import RenderJobRepository
from app.services.events import channel_for_project, channel_for_user, publish
from app.utils import oid, utcnow

TERMINAL = {"completed", "failed", "cancelled"}


class JobService:
    def __init__(self) -> None:
        self.jobs = RenderJobRepository()

    async def create(
        self,
        *,
        kind: str,
        project_id: str,
        owner_id: str,
        settings: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if idempotency_key:
            existing = await self.jobs.by_idempotency(idempotency_key)
            if existing:
                if existing["owner_id"] == owner_id:
                    return existing
                raise ConflictError("Idempotency key already used", code="idempotency_conflict")
        doc = {
            "project_id": oid(project_id),
            "owner_id": oid(owner_id),
            "kind": kind,
            "status": "queued",
            "stage": "queued",
            "progress": 0.0,
            "message": "Queued",
            "error": None,
            "result_export_id": None,
            "settings": settings,
            "attempts": 0,
            "max_attempts": 2,
            "created_at": utcnow(),
            "started_at": None,
            "completed_at": None,
            "updated_at": utcnow(),
            **(extra or {}),
        }
        if idempotency_key:
            doc["idempotency_key"] = idempotency_key
        return await self.jobs.create_job(doc)

    async def get(self, job_id: str, owner_id: str) -> dict[str, Any]:
        job = await self.jobs.get(job_id, owner_id=owner_id)
        if not job:
            raise NotFoundError("Job not found", code="job_not_found")
        return job

    async def update_progress(
        self,
        job_id: str,
        *,
        stage: str,
        progress: float,
        message: str,
        status: str | None = None,
    ) -> dict[str, Any] | None:
        patch: dict[str, Any] = {
            "stage": stage,
            "progress": round(max(0.0, min(100.0, progress)), 2),
            "message": message,
            "updated_at": utcnow(),
        }
        if status:
            patch["status"] = status
            if status == "processing":
                job = await self.jobs.get(job_id)
                if job and not job.get("started_at"):
                    patch["started_at"] = utcnow()
            if status in TERMINAL:
                patch["completed_at"] = utcnow()
        job = await self.jobs.update(job_id, patch)
        if job:
            await self._publish(job)
        return job

    async def set_status(
        self,
        job_id: str,
        status: str,
        *,
        stage: str | None = None,
        message: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any] | None:
        patch: dict[str, Any] = {"status": status, "updated_at": utcnow()}
        if stage:
            patch["stage"] = stage
        if message is not None:
            patch["message"] = message
        if error is not None:
            patch["error"] = error
        if status == "processing":
            job = await self.jobs.get(job_id)
            if job and not job.get("started_at"):
                patch["started_at"] = utcnow()
        if status in TERMINAL:
            patch["completed_at"] = utcnow()
        job = await self.jobs.update(job_id, patch)
        if job:
            await self._publish(job)
        return job

    async def _publish(self, job: dict[str, Any]) -> None:
        event = {
            "event": "job.progress",
            "job_id": job["id"],
            "project_id": job["project_id"],
            "kind": job.get("kind"),
            "status": job.get("status"),
            "stage": job.get("stage"),
            "progress": job.get("progress", 0),
            "message": job.get("message", ""),
            "timestamp": utcnow().isoformat(),
        }
        await publish(channel_for_user(job["owner_id"]), event)
        await publish(channel_for_project(job["project_id"]), event)

    async def request_cancel(self, job_id: str, owner_id: str) -> dict[str, Any]:
        job = await self.get(job_id, owner_id)
        if job["status"] in TERMINAL:
            return job
        updated = await self.jobs.update(
            job_id,
            {
                "status": "cancel_requested",
                "message": "Cancellation requested",
                "updated_at": utcnow(),
            },
        )
        if updated:
            await self._publish(updated)
        return updated or job

    async def retry(self, job_id: str, owner_id: str) -> dict[str, Any]:
        job = await self.get(job_id, owner_id)
        if job["status"] not in {"failed", "cancelled"}:
            raise ConflictError(
                "Only failed or cancelled jobs can be retried", code="job_not_retryable"
            )
        if job.get("attempts", 0) >= job.get("max_attempts", 2):
            raise ConflictError("Retry limit reached", code="retry_limit")
        updated = await self.jobs.update(
            job_id,
            {
                "status": "queued",
                "stage": "queued",
                "progress": 0.0,
                "message": "Requeued",
                "error": None,
                "attempts": job.get("attempts", 0) + 1,
                "started_at": None,
                "completed_at": None,
                "updated_at": utcnow(),
            },
        )
        if updated:
            await self._publish(updated)
        return updated or job

    async def list_project(self, project_id: str, owner_id: str) -> list[dict[str, Any]]:
        return await self.jobs.list_project(project_id)

    async def list_owner(self, owner_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        return await self.jobs.list_owner(owner_id, limit=limit)

    async def is_cancel_requested(self, job_id: str) -> bool:
        job = await self.jobs.get(job_id)
        return bool(job and job.get("status") in {"cancel_requested", "cancelled"})

    async def acknowledge_cancel(self, job_id: str) -> dict[str, Any] | None:
        return await self.set_status(
            job_id, "cancelled", stage="cancelled", message="Job cancelled by worker"
        )
