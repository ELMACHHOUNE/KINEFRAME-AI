from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.exceptions import ForbiddenError, RateLimitError
from app.core.redis import rate_limit
from app.core.security import decode_token
from app.dependencies import get_current_user, require_csrf
from app.repositories.content import AuditRepository
from app.schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    MessageOut,
    ProfileUpdate,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])
service = AuthService()
audit = AuditRepository()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def set_session_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    max_age = settings.jwt_refresh_token_expire_days * 24 * 3600
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=f"{settings.api_base_url}/auth",
        max_age=max_age,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=max_age,
    )


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(settings.refresh_cookie_name, path=f"{settings.api_base_url}/auth")
    response.delete_cookie(settings.csrf_cookie_name, path="/")


async def check_auth_rate(request: Request, key: str) -> None:
    ip = _client_ip(request)
    allowed, _ = await rate_limit(f"auth:{ip}:{key}", settings.auth_rate_limit_per_minute, 60)
    if not allowed:
        raise RateLimitError("Too many authentication attempts. Try again later.")


@router.post("/register", response_model=TokenOut, status_code=201)
async def register(payload: RegisterIn, request: Request, response: Response):
    await check_auth_rate(request, "register")
    user = await service.register(payload.name, payload.email, payload.password)
    session = await service.issue_session(user)
    set_session_cookies(response, session.pop("refresh_token"), session["csrf_token"])
    await audit.log(
        user_id=user["id"],
        action="auth.register",
        ip=_client_ip(request),
    )
    return {**session, "user": service.public_user(user)}


@router.post("/login", response_model=TokenOut)
async def login(payload: LoginIn, request: Request, response: Response):
    await check_auth_rate(request, f"login:{payload.email.lower()}")
    user = await service.authenticate(payload.email, payload.password)
    session = await service.issue_session(user)
    set_session_cookies(response, session.pop("refresh_token"), session["csrf_token"])
    await service.record_login(user)
    await audit.log(user_id=user["id"], action="auth.login", ip=_client_ip(request))
    return {**session, "user": service.public_user(user)}


@router.post("/refresh", response_model=TokenOut)
async def refresh(request: Request, response: Response):
    require_csrf(request)
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_token:
        raise ForbiddenError("Refresh session cookie is missing", code="session_missing")
    session = await service.refresh(refresh_token)
    set_session_cookies(response, session.pop("refresh_token"), session["csrf_token"])
    return session


@router.post("/logout", response_model=MessageOut)
async def logout(request: Request, response: Response):
    require_csrf(request)
    token = request.cookies.get(settings.refresh_cookie_name)
    await service.logout(token)
    clear_session_cookies(response)
    return MessageOut(message="Logged out")


@router.get("/me", response_model=UserOut)
async def me(user=Depends(get_current_user)):
    return service.public_user(user)


@router.patch("/profile", response_model=UserOut)
async def update_profile(payload: ProfileUpdate, user=Depends(get_current_user)):
    preferences = payload.preferences.model_dump() if payload.preferences else None
    updated = await service.update_profile(user, payload.name, preferences)
    return service.public_user(updated)


@router.post("/change-password", response_model=MessageOut)
async def change_password(payload: ChangePasswordIn, user=Depends(get_current_user)):
    await service.change_password(user, payload.current_password, payload.new_password)
    return MessageOut(message="Password changed. Sign in again with your new password.")


@router.post("/forgot-password", response_model=MessageOut)
async def forgot_password(payload: ForgotPasswordIn, request: Request):
    await check_auth_rate(request, f"forgot:{payload.email.lower()}")
    await service.request_password_reset(payload.email)
    return MessageOut(
        message="If an account exists for this email, a reset message has been sent.",
    )


@router.post("/reset-password", response_model=MessageOut)
async def reset_password(payload: ResetPasswordIn, request: Request):
    await check_auth_rate(request, "reset")
    try:
        decode_token(payload.token, expected_type="reset")
    except Exception:  # noqa: BLE001
        pass
    await service.reset_password(payload.token, payload.new_password)
    return MessageOut(message="Password reset. You can sign in now.")


@router.get("/csrf", response_model=MessageOut)
async def csrf_info(request: Request):
    token = request.cookies.get(settings.csrf_cookie_name)
    if not token:
        return JSONResponse(status_code=404, content={"error": {"code": "csrf_missing", "message": "No CSRF cookie"}})
    return MessageOut(message="CSRF token available", detail={"csrf_token": token})
