from __future__ import annotations

import math
import re
import secrets
import unicodedata
import uuid
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id() -> ObjectId:
    return ObjectId()


def new_trace_id(prefix: str = "req") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def oid(value: str | ObjectId | None, *, field: str = "id") -> ObjectId:
    if isinstance(value, ObjectId):
        return value
    if not value or not ObjectId.is_valid(str(value)):
        from app.core.exceptions import ValidationError

        raise ValidationError(f"Invalid {field}", details={"field": field, "value": str(value)})
    return ObjectId(str(value))


def oid_or_none(value: str | ObjectId | None) -> ObjectId | None:
    if value is None or value == "":
        return None
    return oid(value)


def serialize(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, dict):
        return {key: serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(item) for item in value]
    return value


def slugify(value: str, fallback: str = "item") -> str:
    normalized = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    result = re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-").lower()[:60]
    return result or fallback


def safe_filename(value: str) -> str:
    base = (value or "file").replace("\\", "/").split("/")[-1]
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._") or "file"
    return base[:120]


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def seconds_to_frames(seconds: float, fps: int) -> int:
    return max(1, round(float(seconds) * fps))


def frames_to_seconds(frames: int, fps: int) -> float:
    return round(frames / max(1, fps), 3)


def pagination(page: int, page_size: int) -> tuple[int, int]:
    page = max(1, page)
    page_size = max(1, min(100, page_size))
    return (page - 1) * page_size, page_size


def random_token() -> str:
    return secrets.token_urlsafe(48)


def sum_durations(values: list[float]) -> float:
    return math.fsum(values)
