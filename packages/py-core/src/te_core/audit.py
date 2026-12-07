"""Tamper-evident audit log.

Each tenant has its own hash chain: ``hash = sha256(prev_hash || canonical_json(record))``. Any update, delete
or re-ordering of rows breaks the chain, which ``verify_chain`` detects. In Postgres a per-tenant advisory
transaction lock serialises appends so ``seq`` is gap-free and the chain is linear.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from te_core.models.base import utcnow
from te_core.models.platform import AuditLog
from te_core.tenancy import Principal, current_principal

GENESIS = "0" * 64


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


def compute_hash(prev_hash: str, record: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + canonical(record)).encode("utf-8")).hexdigest()


def _record(row: AuditLog) -> dict[str, Any]:
    occurred = row.occurred_at.replace(tzinfo=None) if isinstance(row.occurred_at, datetime) else row.occurred_at
    return {
        "tenant_id": str(row.tenant_id), "seq": row.seq, "occurred_at": occurred.isoformat(timespec="microseconds"),
        "actor_type": row.actor_type, "actor_id": row.actor_id, "action": row.action,
        "entity_type": row.entity_type, "entity_id": row.entity_id, "payload": row.payload,
        "llm_call_id": str(row.llm_call_id) if row.llm_call_id else None,
    }


async def record_audit(
    session: AsyncSession,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str,
    payload: dict[str, Any] | None = None,
    *,
    principal: Principal | None = None,
    llm_call_id: uuid.UUID | None = None,
) -> AuditLog:
    p = principal or current_principal()
    if p is None:
        raise RuntimeError("audit requires a principal (user or system)")
    if session.bind.dialect.name == "postgresql":
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"audit:{p.tenant_id}"})
    last = (await session.execute(
        select(AuditLog.seq, AuditLog.hash).where(AuditLog.tenant_id == p.tenant_id)
        .order_by(AuditLog.seq.desc()).limit(1)
    )).first()
    seq, prev_hash = (last[0] + 1, last[1]) if last else (1, GENESIS)
    row = AuditLog(
        tenant_id=p.tenant_id, seq=seq, occurred_at=utcnow(), actor_type=p.actor_type, actor_id=p.actor_id,
        action=action, entity_type=entity_type, entity_id=str(entity_id), payload=payload or {},
        llm_call_id=llm_call_id, ip=p.ip, user_agent=(p.user_agent or "")[:256] or None, prev_hash=prev_hash,
        hash="",
    )
    row.hash = compute_hash(prev_hash, _record(row))
    session.add(row)
    await session.flush()
    return row


async def verify_chain(session: AsyncSession, tenant_id: uuid.UUID) -> tuple[bool, int, uuid.UUID | None]:
    """Returns (ok, rows_checked, first_broken_row_id)."""
    rows = (await session.execute(
        select(AuditLog).where(AuditLog.tenant_id == tenant_id).order_by(AuditLog.seq)
    )).scalars().all()
    prev, expected_seq = GENESIS, 1
    for row in rows:
        if row.seq != expected_seq or row.prev_hash != prev or compute_hash(prev, _record(row)) != row.hash:
            return False, expected_seq, row.id
        prev, expected_seq = row.hash, expected_seq + 1
    return True, len(rows), None


async def count_audit(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    return int((await session.execute(
        select(func.count()).select_from(AuditLog).where(AuditLog.tenant_id == tenant_id))).scalar_one())
