from __future__ import annotations

from fastapi import APIRouter

from app.ai.providers.vision import provider_status
from app.core.config import settings
from app.core.database import health_counts, ping_database
from app.core.redis import redis_available
from app.repositories.content import AiUsageRepository
from app.schemas.system import AiUsageOut, CapabilityOut, HealthOut, ProviderInfo, SystemInfo

router = APIRouter(tags=["system"])


@router.get("/health/live", response_model=HealthOut)
async def health_live():
    return HealthOut(
        status="ok",
        app=settings.app_name,
        environment=settings.app_env,
        checks={"process": "alive"},
    )


@router.get("/health/ready", response_model=HealthOut)
async def health_ready():
    database = await ping_database()
    storage_ok = True
    checks: dict = {"database": "ok" if database else "unreachable"}
    counts = {}
    if database:
        try:
            counts = await health_counts()
        except Exception:  # noqa: BLE001
            storage_ok = False
    try:
        from app.storage import get_storage

        storage = get_storage()
        await storage.read_bytes("health/nonexistent-probe")
    except FileNotFoundError:
        pass
    except Exception:  # noqa: BLE001
        storage_ok = False
    checks["storage"] = "ok" if storage_ok else "error"
    checks["redis"] = "ok" if redis_available() else "degraded (in-memory fallback)"
    status = "ok" if database and storage_ok else "error"
    if database and not redis_available():
        status = "degraded"
    return HealthOut(
        status=status,
        app=settings.app_name,
        environment=settings.app_env,
        checks={**checks, "counts": counts},
    )


@router.get("/system/info", response_model=SystemInfo)
async def system_info():
    return SystemInfo(
        features=[
            "Multi-page storyboard upload",
            "Contour-based panel detection",
            "Cinematography analysis with uncertainty",
            "Editable shot list and camera keyframes",
            "Frame-accurate timeline and timeline history",
            "AI Director proposals",
            "Deterministic FFmpeg rendering",
            "MP4/WebM exports and downloadable production reports",
        ]
    )


@router.get("/system/capabilities", response_model=CapabilityOut)
@router.get("/ai/capabilities", response_model=CapabilityOut)
async def capabilities():
    import shutil as which_shutil

    gpu = False
    try:
        import torch

        gpu = bool(torch.cuda.is_available())
    except Exception:  # noqa: BLE001
        gpu = False
    providers = [ProviderInfo.model_validate(item) for item in provider_status()]
    return CapabilityOut(
        ai_provider=settings.ai_provider,
        ai_capabilities={
            "panel_detection": "opencv-contour",
            "cinematography": "heuristic",
            "remote_processing": settings.ai_remote_processing_enabled,
        },
        storage_driver=settings.storage_driver,
        task_mode=settings.task_mode,
        redis_available=redis_available(),
        ffmpeg_available=bool(which_shutil.which(settings.ffmpeg_binary)),
        ffprobe_available=bool(which_shutil.which(settings.ffprobe_binary)),
        gpu_available=gpu,
        max_upload_size_mb=settings.max_upload_size_mb,
        max_render_duration_seconds=settings.max_render_duration_seconds,
        formats=["mp4", "webm"],
        resolutions=["720p", "1080p", "4k"],
        ai_providers=[provider.model_dump() for provider in providers],
    )


@router.get("/ai/providers", response_model=list[ProviderInfo])
async def providers():
    return provider_status()


@router.get("/ai/usage", response_model=list[AiUsageOut])
async def usage():
    pipeline = [
        {
            "$group": {
                "_id": {"provider": "$provider", "model_id": "$model_id"},
                "calls": {"$sum": 1},
                "errors": {"$sum": {"$cond": ["$success", 0, 1]}},
                "total_seconds": {"$sum": "$duration_seconds"},
            }
        },
        {"$sort": {"calls": -1}},
    ]
    cursor = await AiUsageRepository().col.aggregate(pipeline)
    rows = await cursor.to_list(length=50)
    return [
        AiUsageOut(
            provider=row["_id"]["provider"],
            model_id=row["_id"]["model_id"],
            calls=row["calls"],
            errors=row["errors"],
            total_seconds=round(row["total_seconds"], 3),
        )
        for row in rows
    ]
