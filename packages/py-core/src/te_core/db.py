"""Async SQLAlchemy engine/session with tenant isolation.

Two layers of tenant isolation (defence in depth):
1. Postgres Row-Level Security: every session sets ``app.tenant_id`` (SET LOCAL) and RLS policies filter rows
   (see apps/api/migrations). Works even if application code forgets a WHERE clause.
2. ORM-level: a ``do_orm_execute`` hook adds ``tenant_id = :current`` to every SELECT on tenant-scoped models,
   so the same guarantee holds on SQLite (tests) and in code paths that bypass RLS (e.g. owner connections).
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from te_core.config import get_settings
from te_core.models.base import TenantScoped
from te_core.tenancy import current_principal

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine, _sessionmaker
    if _engine is None:
        url = get_settings().database_url
        kwargs: dict[str, Any] = {"pool_pre_ping": True}
        if url.startswith("postgresql"):
            kwargs.update(pool_size=10, max_overflow=20)
        elif url.startswith("sqlite") and ":memory:" not in url:
            # SQLite cannot create missing folders; make sure the database's directory exists.
            from pathlib import Path

            db_path = url.split("///", 1)[-1].split("?", 1)[0]
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        _engine = create_async_engine(url, **kwargs)
        _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    get_engine()
    assert _sessionmaker is not None
    return _sessionmaker


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine, _sessionmaker = None, None


@event.listens_for(Session, "do_orm_execute")
def _tenant_filter(state: ORMExecuteState) -> None:
    if not state.is_select or state.execution_options.get("skip_tenant_filter"):
        return
    p = current_principal()
    if p is None:
        return
    tenant_id = p.tenant_id
    state.statement = state.statement.options(
        with_loader_criteria(TenantScoped, lambda cls: cls.tenant_id == tenant_id, include_aliases=True)
    )


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Transactional session bound to the current principal's tenant."""
    sm = get_sessionmaker()
    async with sm() as session:
        p = current_principal()
        if p is not None and session.bind.dialect.name == "postgresql":
            await session.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(p.tenant_id)})
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
