"""Object storage abstraction. Keys are always prefixed with the tenant id (residency + isolation).

- ``LocalStorage``: encrypted files on disk (dev/tests).
- ``S3Storage``: S3 / MinIO with SSE-KMS (prod buckets live in the tenant's region).
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Protocol

from te_core import crypto
from te_core.config import get_settings


class ObjectStorage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...


def object_key(tenant_id: uuid.UUID, *parts: str) -> str:
    safe = [p.replace("..", "_").strip("/") for p in parts]
    return "/".join([f"t/{tenant_id}", *safe])


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise ValueError("invalid key")
        return p

    async def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        p = self._path(key)
        blob = crypto.encrypt(data, aad=key.encode())

        def _write() -> None:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blob)

        await asyncio.to_thread(_write)

    async def get(self, key: str) -> bytes:
        blob = await asyncio.to_thread(self._path(key).read_bytes)
        return crypto.decrypt(blob, aad=key.encode())

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, True)


class S3Storage:
    def __init__(self) -> None:
        import boto3  # local import: optional in dev

        s = get_settings()
        self.bucket = s.s3_bucket
        self.client = boto3.client(
            "s3", endpoint_url=s.s3_endpoint_url, region_name=s.s3_region,
            aws_access_key_id=s.s3_access_key.get_secret_value() if s.s3_access_key else None,
            aws_secret_access_key=s.s3_secret_key.get_secret_value() if s.s3_secret_key else None,
        )

    async def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        extra = {} if get_settings().s3_endpoint_url else {"ServerSideEncryption": "aws:kms"}
        await asyncio.to_thread(self.client.put_object, Bucket=self.bucket, Key=key, Body=data,
                                ContentType=content_type, **extra)

    async def get(self, key: str) -> bytes:
        obj = await asyncio.to_thread(self.client.get_object, Bucket=self.bucket, Key=key)
        return obj["Body"].read()  # type: ignore[no-any-return]

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=key)


_storage: ObjectStorage | None = None


def get_storage() -> ObjectStorage:
    global _storage
    if _storage is None:
        s = get_settings()
        _storage = S3Storage() if s.storage_backend == "s3" else LocalStorage(s.storage_local_root)
    return _storage


def set_storage(storage: ObjectStorage | None) -> None:
    """Test hook."""
    global _storage
    _storage = storage
