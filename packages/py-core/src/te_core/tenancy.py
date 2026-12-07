"""Request-scoped tenant / principal context.

The principal is set by the API auth dependency (or by the worker from the task payload) and read by the DB
layer (Postgres RLS GUC), the audit logger and the LLM gateway (per-tenant redaction policy).
"""
from __future__ import annotations

import uuid
from contextvars import ContextVar, Token
from dataclasses import dataclass, field

# Only the document examiner role exists for now; add roles here (and to security.PERMISSIONS) when needed.
ALL_ROLES = frozenset({"examiner"})


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID | None
    tenant_id: uuid.UUID
    email: str = "system"
    roles: frozenset[str] = field(default_factory=frozenset)
    actor_type: str = "user"  # user | system | api_client
    redaction_level: str = "pii"
    ip: str | None = None
    user_agent: str | None = None

    def has(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))

    @property
    def actor_id(self) -> str:
        return str(self.user_id) if self.user_id else self.actor_type


_current: ContextVar[Principal | None] = ContextVar("te_principal", default=None)


def set_principal(p: Principal | None) -> Token[Principal | None]:
    return _current.set(p)


def reset_principal(token: Token[Principal | None]) -> None:
    _current.reset(token)


def current_principal() -> Principal | None:
    return _current.get()


def system_principal(tenant_id: uuid.UUID, redaction_level: str = "pii") -> Principal:
    return Principal(user_id=None, tenant_id=tenant_id, email="system", roles=frozenset({"system"}),
                     actor_type="system", redaction_level=redaction_level)
