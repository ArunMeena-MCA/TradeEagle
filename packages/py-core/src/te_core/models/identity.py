"""Tenancy & identity: tenants (banks) and users."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from te_core.models.base import Base, IdMixin, TenantScoped, TimestampMixin


class Tenant(IdMixin, TimestampMixin, Base):
    __tablename__ = "tenants"
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(16), default="bank")  # bank | platform
    region: Mapped[str] = mapped_column(String(8), default="IN")  # data-residency cell
    redaction_level: Mapped[str] = mapped_column(String(8), default="pii")  # none | pii | strict
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)  # tolerances, SLA, enabled rules ...
    status: Mapped[str] = mapped_column(String(16), default="active")



class User(IdMixin, TimestampMixin, TenantScoped, Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email"),)
    external_sub: Mapped[str | None] = mapped_column(String(128), unique=True)  # Keycloak subject
    email: Mapped[str] = mapped_column(String(254))
    display_name: Mapped[str] = mapped_column(String(200))
    roles: Mapped[list[Any]] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(String(16), default="active")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
