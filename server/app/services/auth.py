from __future__ import annotations

import time
from typing import Any

from app.core.config import settings
from app.core.exceptions import ConflictError, UnauthorizedError, ValidationError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_csrf_token,
    create_refresh_token,
    create_reset_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.repositories.users import (
    PasswordResetRepository,
    RefreshTokenRepository,
    UserRepository,
)
from app.utils import utcnow

logger = get_logger(__name__)


class AuthService:
    def __init__(self) -> None:
        self.users = UserRepository()
        self.refresh_tokens = RefreshTokenRepository()
        self.reset_tokens = PasswordResetRepository()

    @staticmethod
    def public_user(user: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": user["id"],
            "name": user.get("name", ""),
            "email": user.get("email", ""),
            "role": user.get("role", "artist"),
            "avatar_asset_id": user.get("avatar_asset_id"),
            "preferences": user.get("preferences") or {"theme": "dark", "language": "en"},
            "created_at": user["created_at"],
            "updated_at": user["updated_at"],
        }

    async def register(self, name: str, email: str, password: str) -> dict[str, Any]:
        existing = await self.users.by_email(email)
        if existing:
            raise ConflictError("An account with this email already exists", code="email_in_use")
        user = await self.users.create_user(name, email, hash_password(password))
        return user

    async def authenticate(self, email: str, password: str) -> dict[str, Any]:
        user = await self.users.by_email(email)
        if not user or not verify_password(password, user.get("password_hash", "")):
            raise UnauthorizedError("Invalid email or password", code="invalid_credentials")
        return user

    async def issue_session(
        self, user: dict[str, Any], *, family: str | None = None
    ) -> dict[str, Any]:
        access, expires_at = create_access_token(user["id"], user.get("role", "artist"))
        refresh_token, family, refresh_expires = create_refresh_token(user["id"], family)
        payload = decode_token(refresh_token, expected_type="refresh")
        await self.refresh_tokens.create_token(
            user_id=user["id"],
            token_hash=hash_token(refresh_token),
            family=family,
            jti=payload["jti"],
            expires_at=refresh_expires,
        )
        return {
            "access_token": access,
            "token_type": "bearer",
            "expires_at": expires_at,
            "csrf_token": create_csrf_token(),
            "refresh_token": refresh_token,
            "user": self.public_user(user),
        }

    async def refresh(self, refresh_token: str) -> dict[str, Any]:
        token_hash = hash_token(refresh_token)
        stored = await self.refresh_tokens.by_hash(token_hash)
        if not stored:
            raise UnauthorizedError("Session not found", code="session_not_found")
        if stored.get("revoked_at") is not None:
            await self.refresh_tokens.revoke_family(stored["family"], reason="reuse_detected")
            raise UnauthorizedError("Session reuse detected", code="refresh_reuse")
        expires_at = stored.get("expires_at")
        if isinstance(expires_at, str):
            from datetime import datetime

            expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        if expires_at and expires_at <= utcnow():
            raise UnauthorizedError("Session expired", code="session_expired")
        user = await self.users.get(stored["user_id"])
        if not user:
            raise UnauthorizedError("User no longer exists", code="user_missing")
        await self.refresh_tokens.revoke(token_hash, reason="rotated")
        return await self.issue_session(user, family=stored["family"])

    async def logout(self, refresh_token: str | None) -> None:
        if refresh_token:
            await self.refresh_tokens.revoke(hash_token(refresh_token), reason="logout")

    async def change_password(
        self, user: dict[str, Any], current_password: str, new_password: str
    ) -> None:
        if not verify_password(current_password, user.get("password_hash", "")):
            raise UnauthorizedError("Current password is incorrect", code="invalid_password")
        if len(new_password) < 8:
            raise ValidationError("New password is too short")
        await self.users.update(user["id"], {"password_hash": hash_password(new_password)})
        await self.refresh_tokens.revoke_all(user["id"], reason="password_change")

    async def update_profile(
        self, user: dict[str, Any], name: str | None, preferences: dict | None
    ) -> dict[str, Any]:
        patch: dict[str, Any] = {}
        if name is not None:
            patch["name"] = " ".join(name.split())
        if preferences is not None:
            patch["preferences"] = preferences
        updated = await self.users.update(user["id"], patch)
        if not updated:
            raise UnauthorizedError("User not found")
        return updated

    async def request_password_reset(self, email: str) -> None:
        user = await self.users.by_email(email)
        if not user:
            return
        raw, expires = create_reset_token()
        await self.reset_tokens.create_reset(user["id"], hash_token(raw), expires)
        if settings.mail_provider == "console":
            logger.warning(
                "password_reset_link",
                extra={
                    "event": "password_reset_link",
                    "email": email,
                    "reset_token": raw,
                    "expires_at": expires.isoformat(),
                },
            )
        else:
            await _send_smtp(
                to=email,
                subject="Reset your KINÉFRAME AI password",
                body=f"Reset token (valid 30 minutes): {raw}",
            )

    async def reset_password(self, token: str, new_password: str) -> None:
        record = await self.reset_tokens.consume(hash_token(token))
        if not record:
            raise ValidationError("Reset token is invalid or expired", code="invalid_reset_token")
        await self.users.update(record["user_id"], {"password_hash": hash_password(new_password)})
        await self.refresh_tokens.revoke_all(record["user_id"], reason="password_reset")

    async def record_login(self, user: dict[str, Any]) -> None:
        await self.users.touch(user["id"])


async def _send_smtp(*, to: str, subject: str, body: str) -> None:
    import asyncio
    import smtplib
    from email.message import EmailMessage

    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    def _send() -> None:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.send_message(message)

    started = time.perf_counter()
    await asyncio.to_thread(_send)
    logger.info(
        "smtp_email_sent",
        extra={"event": "smtp_email_sent", "duration_ms": int((time.perf_counter() - started) * 1000)},
    )
