from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import Depends, Query, Request, WebSocket
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import decode_token
from app.repositories.projects import ProjectRepository
from app.repositories.users import UserRepository

bearer = HTTPBearer(auto_error=False)
optional_bearer = HTTPBearer(auto_error=False)
users = UserRepository()
projects = ProjectRepository()


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication required")
    payload = decode_token(credentials.credentials, expected_type="access")
    user = await users.get(payload["sub"])
    if not user:
        raise UnauthorizedError("User not found")
    request.state.user_id = user["id"]
    return user


async def get_optional_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(optional_bearer)],
) -> dict[str, Any] | None:
    if credentials is None:
        return None
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except UnauthorizedError:
        return None
    return await users.get(payload["sub"])


async def get_admin_user(
    user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    if user.get("role") != "admin":
        raise ForbiddenError("Administrator access required")
    return user


async def get_owned_project(
    project_id: str,
    user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    project = await projects.get(project_id, owner_id=user["id"])
    if not project:
        raise NotFoundError("Project not found", code="project_not_found")
    return project


async def get_owned_asset(
    asset_id: str,
    user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    from app.repositories.projects import AssetRepository

    asset = await AssetRepository().get(asset_id, owner_id=user["id"])
    if not asset:
        raise NotFoundError("Asset not found", code="asset_not_found")
    return asset


def require_csrf(request: Request) -> None:
    cookie = request.cookies.get(settings.csrf_cookie_name)
    header = request.headers.get("x-csrf-token")
    if cookie and (not header or not hmac.compare_digest(cookie, header)):
        raise ForbiddenError("CSRF token validation failed", code="csrf_failed")


class PaginationParams:
    def __init__(
        self,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> None:
        self.page = page
        self.page_size = page_size

    @property
    def skip(self) -> int:
        return (self.page - 1) * self.page_size


async def websocket_user(websocket: WebSocket, token: str | None) -> dict[str, Any]:
    if not token:
        raise UnauthorizedError("WebSocket token required")
    payload = decode_token(token, expected_type="access")
    user = await users.get(payload["sub"])
    if not user:
        raise UnauthorizedError("User not found")
    return user
