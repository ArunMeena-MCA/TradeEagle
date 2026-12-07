"""Authentication (JWT) and role-based permissions.

- ``auth_mode=dev``: HS256 tokens minted by ``POST /auth/dev-token`` (never enabled outside dev/test).
- ``auth_mode=oidc``: Keycloak RS256 access tokens validated against the realm JWKS (cached).
  Expected claims: ``sub``, ``email``, ``tenant`` (realm per bank), ``realm_access.roles``.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import jwt

from te_core.config import get_settings
from te_core.errors import Forbidden, Unauthorized
from te_core.tenancy import ALL_ROLES, Principal

# Permission -> roles allowed. Checked in API dependencies.
PERMISSIONS: dict[str, frozenset[str]] = {
    "documents:read": frozenset({"examiner"}),
    "documents:verify": frozenset({"examiner"}),
}


def require(principal: Principal, permission: str) -> None:
    allowed = PERMISSIONS[permission]
    if not principal.roles & allowed:
        raise Forbidden(f"missing permission {permission}")


@dataclass(frozen=True)
class TokenClaims:
    sub: str
    email: str
    tenant_slug: str
    roles: frozenset[str]
    name: str


def issue_dev_token(email: str, roles: list[str], tenant_slug: str) -> str:
    s = get_settings()
    if not s.is_dev or s.auth_mode != "dev":
        raise Forbidden("dev tokens are disabled")
    bad = set(roles) - ALL_ROLES
    if bad:
        raise Unauthorized(f"unknown roles: {sorted(bad)}")
    now = int(time.time())
    claims = {"sub": f"dev|{tenant_slug}|{email}", "email": email, "tenant": tenant_slug,
              "roles": roles, "name": email.split("@")[0], "iat": now, "exp": now + s.token_ttl_seconds,
              "iss": "tradeeagle-dev", "aud": s.oidc_audience}
    return jwt.encode(claims, s.dev_jwt_secret.get_secret_value(), algorithm="HS256")


class _JwksCache:
    def __init__(self) -> None:
        self.client: jwt.PyJWKClient | None = None

    def get(self) -> jwt.PyJWKClient:
        if self.client is None:
            issuer = get_settings().oidc_issuer.rstrip("/")
            self.client = jwt.PyJWKClient(f"{issuer}/protocol/openid-connect/certs", cache_keys=True,
                                          lifespan=3600)
        return self.client


_jwks = _JwksCache()


def decode_token(token: str) -> TokenClaims:
    s = get_settings()
    try:
        if s.auth_mode == "dev":
            data: dict[str, Any] = jwt.decode(token, s.dev_jwt_secret.get_secret_value(), algorithms=["HS256"],
                                              audience=s.oidc_audience)
            roles = data.get("roles", [])
        else:
            key = _jwks.get().get_signing_key_from_jwt(token)
            data = jwt.decode(token, key.key, algorithms=["RS256"], audience=s.oidc_audience,
                              issuer=s.oidc_issuer)
            roles = data.get("realm_access", {}).get("roles", [])
    except jwt.PyJWTError as e:
        raise Unauthorized(f"invalid token: {e}") from e
    tenant = data.get("tenant")
    if not tenant:
        raise Unauthorized("token has no tenant claim")
    return TokenClaims(sub=str(data["sub"]), email=str(data.get("email", "")), tenant_slug=str(tenant),
                       roles=frozenset(r for r in roles if r in ALL_ROLES),
                       name=str(data.get("name") or data.get("preferred_username") or data.get("email", "")))
