"""Request dependencies: authentication -> principal (tenant, user) -> tenant-bound DB session."""
from __future__ import annotations

from collections.abc import AsyncIterator, Callable

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from te_core.config import get_settings
from te_core.db import get_sessionmaker
from te_core.errors import Unauthorized
from te_core.models import Tenant, User
from te_core.models.base import utcnow
from te_core.security import decode_token, require
from te_core.tenancy import Principal, set_principal


async def _resolve(request: Request) -> Principal:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise Unauthorized("missing bearer token")
    claims = decode_token(auth[7:].strip())
    s = get_settings()
    sm = get_sessionmaker()
    async with sm() as session:
        if session.bind.dialect.name == "postgresql":
            # RLS policy on users allows cross-tenant reads only during identity resolution
            from sqlalchemy import text

            await session.execute(text("SELECT set_config('app.identity_lookup', 'on', true)"))
        q = select(Tenant).where(Tenant.slug == claims.tenant_slug).execution_options(skip_tenant_filter=True)
        tenant = (await session.execute(q)).scalar_one_or_none()
        if tenant is None:
            if not s.is_dev:
                raise Unauthorized("unknown tenant")
            tenant = Tenant(slug=claims.tenant_slug, name=claims.tenant_slug.replace("-", " ").title(),
                            region=s.region, redaction_level=s.redaction_level_default)
            session.add(tenant)
            await session.flush()
        user = (await session.execute(select(User).where(User.external_sub == claims.sub)
                                      .execution_options(skip_tenant_filter=True))).scalar_one_or_none()
        if user is None:
            user = User(tenant_id=tenant.id, external_sub=claims.sub, email=claims.email,
                        display_name=claims.name, roles=sorted(claims.roles))
            session.add(user)
        user.roles, user.last_login_at = sorted(claims.roles), utcnow()
        await session.commit()
        return Principal(user_id=user.id, tenant_id=tenant.id, email=claims.email, roles=claims.roles,
                         redaction_level=tenant.redaction_level, ip=request.client.host if request.client else None,
                         user_agent=request.headers.get("user-agent"))


async def get_principal(request: Request) -> Principal:
    p = await _resolve(request)
    set_principal(p)
    request.state.principal = p
    return p


async def get_session(p: Principal = Depends(get_principal)) -> AsyncIterator[AsyncSession]:
    from te_core.db import session_scope

    async with session_scope() as session:
        yield session


def perm(permission: str) -> Callable[..., Principal]:
    async def dep(p: Principal = Depends(get_principal)) -> Principal:
        require(p, permission)
        return p

    return dep  # type: ignore[return-value]
