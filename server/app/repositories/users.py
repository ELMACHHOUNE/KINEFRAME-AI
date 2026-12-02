from __future__ import annotations

from typing import Any

from app.repositories.base import BaseRepository, document_out
from app.utils import oid, utcnow


class UserRepository(BaseRepository):
    collection_name = "users"

    async def by_email(self, email: str) -> dict[str, Any] | None:
        return document_out(await self.col.find_one({"email": email.lower().strip()}))

    async def create_user(
        self, name: str, email: str, password_hash: str, role: str = "artist"
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "name": name,
                "email": email.lower().strip(),
                "password_hash": password_hash,
                "role": role,
                "avatar_asset_id": None,
                "preferences": {"theme": "dark", "language": "en"},
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def touch(self, user_id: str) -> None:
        await self.col.update_one({"_id": oid(user_id)}, {"$set": {"updated_at": utcnow()}})


class RefreshTokenRepository(BaseRepository):
    collection_name = "refresh_tokens"

    async def create_token(
        self,
        *,
        user_id: str,
        token_hash: str,
        family: str,
        jti: str,
        expires_at,
    ) -> dict[str, Any]:
        return await self.insert(
            {
                "user_id": oid(user_id),
                "token_hash": token_hash,
                "family": family,
                "jti": jti,
                "expires_at": expires_at,
                "revoked_at": None,
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )

    async def by_hash(self, token_hash: str) -> dict[str, Any] | None:
        return document_out(await self.col.find_one({"token_hash": token_hash}))

    async def revoke(self, token_hash: str, *, reason: str = "logout") -> None:
        await self.col.update_one(
            {"token_hash": token_hash, "revoked_at": None},
            {"$set": {"revoked_at": utcnow(), "revoke_reason": reason}},
        )

    async def revoke_family(self, family: str, *, reason: str = "reuse_detected") -> int:
        result = await self.col.update_many(
            {"family": family, "revoked_at": None},
            {"$set": {"revoked_at": utcnow(), "revoke_reason": reason}},
        )
        return result.modified_count

    async def revoke_all(self, user_id: str, *, reason: str = "password_change") -> int:
        result = await self.col.update_many(
            {"user_id": oid(user_id), "revoked_at": None},
            {"$set": {"revoked_at": utcnow(), "revoke_reason": reason}},
        )
        return result.modified_count


class PasswordResetRepository(BaseRepository):
    collection_name = "password_reset_tokens"

    async def create_reset(self, user_id: str, token_hash: str, expires_at) -> dict[str, Any]:
        return await self.insert(
            {
                "user_id": oid(user_id),
                "token_hash": token_hash,
                "expires_at": expires_at,
                "used_at": None,
            }
        )

    async def consume(self, token_hash: str) -> dict[str, Any] | None:
        return document_out(
            await self.col.find_one_and_update(
                {"token_hash": token_hash, "used_at": None, "expires_at": {"$gt": utcnow()}},
                {"$set": {"used_at": utcnow()}},
            )
        )
