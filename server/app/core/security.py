from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, ValueError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except ValueError:
        return False


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_access_token(user_id: str, role: str) -> tuple[str, datetime]:
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    payload = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": secrets.token_hex(8),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires


def create_refresh_token(user_id: str, family: str | None = None) -> tuple[str, str, datetime]:
    now = datetime.now(UTC)
    expires = now + timedelta(days=settings.jwt_refresh_token_expire_days)
    jti = secrets.token_urlsafe(24)
    family = family or secrets.token_hex(12)
    raw = f"{jti}.{secrets.token_urlsafe(32)}"
    payload = {
        "sub": user_id,
        "type": "refresh",
        "jti": jti,
        "family": family,
        "exp": int(expires.timestamp()),
        "iat": int(now.timestamp()),
        "secret": raw.split(".", 1)[1],
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, family, expires


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token expired", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid token", code="invalid_token") from exc
    if payload.get("type") != expected_type:
        raise UnauthorizedError("Invalid token type", code="invalid_token_type")
    return payload


def create_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def create_reset_token() -> tuple[str, datetime]:
    raw = secrets.token_urlsafe(40)
    expires = datetime.now(UTC) + timedelta(minutes=settings.jwt_reset_token_expire_minutes)
    return raw, expires
