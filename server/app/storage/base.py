from __future__ import annotations

import asyncio
import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import settings


class StorageAdapter(ABC):
    @abstractmethod
    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None: ...

    @abstractmethod
    async def read_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    async def exists(self, key: str) -> bool: ...

    @abstractmethod
    async def delete(self, key: str) -> None: ...

    @abstractmethod
    async def delete_prefix(self, prefix: str) -> int: ...

    @abstractmethod
    async def size(self, key: str) -> int: ...

    @abstractmethod
    def local_path(self, key: str) -> Path | None: ...

    async def iter_chunks(self, key: str, chunk_size: int = 1024 * 1024):
        data = await self.read_bytes(key)
        for index in range(0, len(data), chunk_size):
            yield data[index : index + chunk_size]


class LocalStorage(StorageAdapter):
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        candidate = (self.root / key).resolve()
        if self.root not in candidate.parents and candidate != self.root:
            raise ValueError("Path traversal blocked")
        return candidate

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)

    async def read_bytes(self, key: str) -> bytes:
        return await asyncio.to_thread(self._path(key).read_bytes)

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self._path(key).is_file)

    async def delete(self, key: str) -> None:
        path = self._path(key)
        if path.is_file():
            await asyncio.to_thread(path.unlink)

    async def delete_prefix(self, prefix: str) -> int:
        path = self._path(prefix)
        if not path.exists():
            return 0
        count = 0
        if path.is_file():
            await asyncio.to_thread(path.unlink)
            return 1
        for child in path.rglob("*"):
            if child.is_file():
                count += 1
        await asyncio.to_thread(shutil.rmtree, path, True)
        return count

    async def size(self, key: str) -> int:
        path = self._path(key)
        return await asyncio.to_thread(path.stat().st_size) if path.is_file() else 0

    def local_path(self, key: str) -> Path | None:
        return self._path(key)

    async def iter_chunks(self, key: str, chunk_size: int = 1024 * 1024):
        path = self._path(key)
        with open(path, "rb") as file:
            while True:
                chunk = await asyncio.to_thread(file.read, chunk_size)
                if not chunk:
                    break
                yield chunk


class S3Storage(StorageAdapter):
    def __init__(self) -> None:
        import boto3

        self.bucket = settings.s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
        )

    async def ensure_bucket(self) -> None:
        def _ensure() -> None:
            try:
                self.client.head_bucket(Bucket=self.bucket)
            except Exception:  # noqa: BLE001
                self.client.create_bucket(Bucket=self.bucket)

        await asyncio.to_thread(_ensure)

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    async def read_bytes(self, key: str) -> bytes:
        def _read() -> bytes:
            try:
                response = self.client.get_object(Bucket=self.bucket, Key=key)
                return response["Body"].read()
            except Exception as exc:  # noqa: BLE001
                error_code = str(getattr(exc, "response", {}).get("Error", {}).get("Code", ""))
                if error_code in {"NoSuchKey", "404", "NotFound"}:
                    raise FileNotFoundError(key) from exc
                raise

        return await asyncio.to_thread(_read)

    async def exists(self, key: str) -> bool:
        def _exists() -> bool:
            try:
                self.client.head_object(Bucket=self.bucket, Key=key)
                return True
            except Exception:  # noqa: BLE001
                return False

        return await asyncio.to_thread(_exists)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=key)

    async def delete_prefix(self, prefix: str) -> int:
        def _delete() -> int:
            count = 0
            paginator = self.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                items = page.get("Contents", [])
                if items:
                    self.client.delete_objects(
                        Bucket=self.bucket,
                        Delete={"Objects": [{"Key": item["Key"]} for item in items]},
                    )
                    count += len(items)
            return count

        return await asyncio.to_thread(_delete)

    async def size(self, key: str) -> int:
        def _size() -> int:
            try:
                return int(self.client.head_object(Bucket=self.bucket, Key=key)["ContentLength"])
            except Exception:  # noqa: BLE001
                return 0

        return await asyncio.to_thread(_size)

    def local_path(self, key: str) -> Path | None:
        return None

    async def iter_chunks(self, key: str, chunk_size: int = 1024 * 1024):
        response = await asyncio.to_thread(self.client.get_object, Bucket=self.bucket, Key=key)
        body = response["Body"]
        while True:
            chunk = await asyncio.to_thread(body.read, chunk_size)
            if not chunk:
                break
            yield chunk


_adapter: StorageAdapter | None = None


def get_storage() -> StorageAdapter:
    global _adapter
    if _adapter is None:
        _adapter = S3Storage() if settings.storage_driver == "s3" else LocalStorage(settings.local_storage_path)
    return _adapter


async def init_storage() -> None:
    storage = get_storage()
    if isinstance(storage, S3Storage):
        await storage.ensure_bucket()
