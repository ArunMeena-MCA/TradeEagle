"""Celery tasks. Each task restores the tenant principal so RLS, audit and redaction policy apply in the worker."""
from __future__ import annotations

import asyncio
import uuid
from typing import Any

from te_core.db import dispose_engine
from te_core.logging import get_logger
from te_core.tenancy import Principal

from te_worker.celery_app import app

log = get_logger(__name__)


def _run(coro: Any) -> Any:
    async def wrapper() -> Any:
        try:
            return await coro
        finally:
            await dispose_engine()  # each task gets a fresh loop; don't reuse pooled connections across loops

    return asyncio.run(wrapper())


def principal_from_payload(d: dict[str, Any]) -> Principal:
    return Principal(user_id=uuid.UUID(d["user_id"]) if d.get("user_id") else None,
                     tenant_id=uuid.UUID(d["tenant_id"]), email=d.get("email", "system"),
                     roles=frozenset(d.get("roles", [])),
                     actor_type=d.get("actor_type", "user"), redaction_level=d.get("redaction_level", "pii"))


@app.task(name="te_worker.tasks.process_verification_pack", bind=True, max_retries=1, default_retry_delay=60)
def process_verification_pack(self: Any, pack_id: str, principal: dict[str, Any]) -> None:
    from te_engine.verification import process_pack

    _run(process_pack(uuid.UUID(pack_id), principal_from_payload(principal)))
