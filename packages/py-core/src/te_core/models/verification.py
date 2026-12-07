"""Document verification (dashboard): packs of uploaded documents and their per-document verdicts."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from te_core.models.base import Base, IdMixin, JsonType, TenantScoped, TimestampMixin


class VerificationPack(IdMixin, TimestampMixin, TenantScoped, Base):
    """One trade deal: the documents uploaded together are cross-checked against each other."""

    __tablename__ = "verification_packs"
    name: Mapped[str] = mapped_column(String(200))
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class VerifiedDocument(IdMixin, TimestampMixin, TenantScoped, Base):
    """A logical document (a multi-document PDF produces several rows sharing ``storage_key``)."""

    __tablename__ = "verified_documents"
    pack_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("verification_packs.id", ondelete="CASCADE"),
                                               index=True)
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(512))
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    file_page_count: Mapped[int] = mapped_column(Integer, default=1)
    page_from: Mapped[int] = mapped_column(Integer, default=1)
    page_to: Mapped[int] = mapped_column(Integer, default=1)
    doc_type: Mapped[str] = mapped_column(String(40), default="other")
    doc_type_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    # pipeline step shown live in the UI: queued | reading | classifying | extracting | checking | done
    stage: Mapped[str | None] = mapped_column(String(16), default="queued")
    stage_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    score: Mapped[float | None] = mapped_column(Float)
    counts: Mapped[dict[str, Any]] = mapped_column(default=dict)
    headline: Mapped[str | None] = mapped_column(Text)
    key_fields: Mapped[dict[str, Any]] = mapped_column(default=dict)
    file_info: Mapped[dict[str, Any]] = mapped_column(default=dict)
    ocr: Mapped[list[Any]] = mapped_column(default=list)  # pages with lines (citation targets)
    extracted: Mapped[dict[str, Any] | None] = mapped_column()  # te_domain model dump (Evidenced values)
    fields: Mapped[list[Any]] = mapped_column(default=list)  # flattened for the UI
    results: Mapped[list[Any]] = mapped_column(default=list)  # rule results
    manual_checks: Mapped[list[Any]] = mapped_column(default=list)
    extraction: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    rulebook_version: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_decision: Mapped[str | None] = mapped_column(String(16))
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(254))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
