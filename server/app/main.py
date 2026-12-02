from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import connect_database, disconnect_database
from app.core.logging import configure_logging, get_logger
from app.core.redis import close_redis, init_redis
from app.middleware.setup import install_error_handlers, install_middleware
from app.schemas.system import HealthOut
from app.services.events import set_main_loop, start_listener, stop_listener
from app.storage import init_storage
from app.websockets.router import router as websocket_router

configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    problems = settings.validate_production()
    if problems:
        raise RuntimeError("; ".join(problems))
    set_main_loop(asyncio.get_running_loop())
    await connect_database()
    await init_redis()
    await init_storage()
    await start_listener()
    logger.info(
        "app_started",
        extra={"event": "app_started"},
    )
    try:
        yield
    finally:
        await stop_listener()
        await close_redis()
        await disconnect_database()
        logger.info("app_stopped", extra={"event": "app_stopped"})


app = FastAPI(
    title="KINEFRAME AI API",
    description="From Sketch to Motion. Storyboard-to-animatic production API.",
    version="0.1.0",
    docs_url="/api/docs" if settings.enable_docs else None,
    redoc_url="/api/redoc" if settings.enable_docs else None,
    openapi_url="/api/openapi.json" if settings.enable_docs else None,
    lifespan=lifespan,
)

install_middleware(app)
install_error_handlers(app)
app.include_router(api_router, prefix=settings.api_base_url)
app.include_router(websocket_router)
app.include_router(websocket_router, prefix=settings.api_base_url)

from app.api.v1.endpoints.system import health_live, health_ready  # noqa: E402

app.add_api_route("/health/live", health_live, methods=["GET"], response_model=HealthOut, tags=["system"])
app.add_api_route("/health/ready", health_ready, methods=["GET"], response_model=HealthOut, tags=["system"])


@app.get("/", include_in_schema=False)
async def root():
    return {
        "name": "KINEFRAME AI",
        "tagline": "From Sketch to Motion.",
        "api": settings.api_base_url,
        "docs": "/api/docs" if settings.enable_docs else None,
    }


@app.get("/api", include_in_schema=False)
async def api_root():
    return {
        "name": "KINEFRAME AI API",
        "version": "0.1.0",
        "base": settings.api_base_url,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=settings.app_debug)
