from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from te_core.config import get_settings
from te_core.models import Tenant
from te_core.security import issue_dev_token
from te_core.tenancy import Principal

from te_api.deps import get_principal, get_session

router = APIRouter(tags=["auth"])


class DevTokenRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    roles: list[str] = Field(min_length=1)
    tenant_slug: str = "demo-bank"


@router.post("/auth/dev-token")
async def dev_token(body: DevTokenRequest) -> dict[str, Any]:
    """Development-only login. Disabled unless ENV in (dev,test) and AUTH_MODE=dev."""
    token = issue_dev_token(body.email, body.roles, body.tenant_slug)
    return {"access_token": token, "token_type": "bearer", "expires_in": get_settings().token_ttl_seconds}


@router.get("/me")
async def me(p: Principal = Depends(get_principal), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    tenant = await session.get(Tenant, p.tenant_id)
    assert tenant is not None
    return {"user_id": str(p.user_id), "email": p.email, "display_name": p.email.split("@")[0],
            "roles": sorted(p.roles),
            "tenant": {"id": str(tenant.id), "slug": tenant.slug, "name": tenant.name, "type": tenant.type}}
