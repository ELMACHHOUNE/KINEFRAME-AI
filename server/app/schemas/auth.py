from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class PyModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class UserPreferences(PyModel):
    theme: Literal["dark", "light"] = "dark"
    language: Literal["en", "fr"] = "en"


class UserOut(PyModel):
    id: str
    name: str
    email: EmailStr
    role: Literal["artist", "admin"] = "artist"
    avatar_asset_id: str | None = None
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    created_at: datetime
    updated_at: datetime


class RegisterIn(PyModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Name is required")
        return value

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        if value.lower() in {"password", "12345678", "qwertyui"}:
            raise ValueError("Password is too common")
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password must contain letters and numbers")
        return value


class LoginIn(PyModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenOut(PyModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    csrf_token: str
    user: UserOut


class ProfileUpdate(PyModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    preferences: UserPreferences | None = None


class ChangePasswordIn(PyModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordIn(PyModel):
    email: EmailStr


class ResetPasswordIn(PyModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)


class MessageOut(PyModel):
    message: str
    detail: dict[str, Any] | None = None
