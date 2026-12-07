"""Platform tables: LLM call log and hash-chained audit log."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Index, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from te_core.models.base import Base, IdMixin, TenantScoped, utcnow


class LlmCall(IdMixin, TenantScoped, Base):
    """One row per LLM request. Prompts/responses are stored redacted; raw payloads go to object storage."""

    __tablename__ = "llm_calls"
    route: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    prompt_id: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(16))
    prompt_hash: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str | None] = mapped_column(String(512))
    response_key: Mapped[str | None] = mapped_column(String(512))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16))  # ok | schema_error | provider_error | fallback_ok
    error: Mapped[str | None] = mapped_column(Text)
    redaction_summary: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # the verified document (uploaded file) the call was made for; name kept from the original schema
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(IdMixin, TenantScoped, Base):
    """Insert-only, per-tenant hash chain. DB role for the app has no UPDATE/DELETE grant on this table."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_tenant_seq", "tenant_id", "seq", unique=True),
                      Index("ix_audit_entity", "entity_type", "entity_id"))
    seq: Mapped[int] = mapped_column(BigInteger)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor_type: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    llm_call_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(256))
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))

