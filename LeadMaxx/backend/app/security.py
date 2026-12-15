import os
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

import jwt
import sqlalchemy as sa
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from app.db import engine
from app.tables import principals, sales_actors, workspaces

Kind = Literal["human", "agent"]

ROLE_PERMISSIONS = {
    "cro": frozenset(
        {
            "leads:read",
            "leads:export",
            "analytics:read",
            "planner:read",
            "crm:write",
            "crm:sync",
            "sales:read",
            "approvals:write",
            "learning:write",
            "audit:read",
        }
    ),
    "marketing_ops": frozenset(
        {
            "leads:read",
            "leads:write",
            "leads:export",
            "imports:write",
            "analytics:read",
            "crm:write",
            "crm:sync",
            "sales:read",
        }
    ),
    "sales_rep": frozenset({"leads:read", "sales:read"}),
    "analytics_agent": frozenset({"leads:read", "analytics:read", "planner:read"}),
    "crm_agent": frozenset({"leads:read", "crm:write"}),
    "sales_agent": frozenset({"leads:read", "sales:read", "sales:report_own"}),
}
ASSIGNED_ROLES = frozenset({"sales_rep", "sales_agent"})

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Actor:
    id: UUID
    workspace_id: UUID
    workspace_name: str
    currency: str
    timezone: str
    kind: Kind
    role: str
    sales_actor_id: UUID | None
    scopes: frozenset[str]

    @property
    def permissions(self) -> frozenset[str]:
        configured = ROLE_PERMISSIONS.get(self.role, frozenset())
        return configured & self.scopes if self.kind == "agent" else configured


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Invalid or missing bearer token", {"WWW-Authenticate": "Bearer"}
    )


@lru_cache
def keyset(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_jwk_set=True, lifespan=120, timeout=3)


def verified_claims(token: str, audience: str = "leadmaxx-api") -> dict:
    issuer = os.getenv("OIDC_ISSUER")
    jwks_url = os.getenv("OIDC_JWKS_URL")
    if not issuer or not jwks_url:
        raise HTTPException(503, "Identity provider unavailable")
    try:
        if jwt.get_unverified_header(token).get("alg") != "RS256":
            raise unauthorized()
        key = keyset(jwks_url).get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=audience,
            issuer=issuer,
            options={"require": ["sub", "exp", "iss", "aud", "iat"]},
        )
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "Identity provider unavailable") from None
    except (jwt.InvalidTokenError, jwt.PyJWKClientError, TypeError, ValueError):
        raise unauthorized() from None


def actor_for_token(token: str, audience: str = "leadmaxx-api") -> Actor:
    if len(token) > 8192:
        raise unauthorized()
    claims = verified_claims(token, audience)
    client = claims.get("azp")
    scope = claims.get("scope")
    if not isinstance(scope, str) or "leadmaxx" not in scope.split():
        raise unauthorized()
    if client == "leadmaxx-web":
        subject, kind = claims["sub"], "human"
    elif (
        client in ("leadmaxx-analytics", "leadmaxx-crm", "leadmaxx-sales")
        and claims.get("preferred_username") == f"service-account-{client}"
    ):
        subject, kind = claims["preferred_username"], "agent"
    else:
        raise unauthorized()
    actors = principals.join(
        workspaces, principals.c.workspace_id == workspaces.c.id
    ).outerjoin(
        sales_actors,
        sa.and_(
            sales_actors.c.principal_id == principals.c.id,
            sales_actors.c.active.is_(True),
        ),
    )
    query = (
        sa.select(
            principals.c.id,
            principals.c.workspace_id,
            principals.c.role,
            workspaces.c.name,
            workspaces.c.currency,
            workspaces.c.timezone,
            sales_actors.c.id.label("sales_actor_id"),
        )
        .select_from(actors)
        .where(
            principals.c.issuer == claims["iss"],
            principals.c.subject == subject,
            principals.c.active.is_(True),
            principals.c.kind == kind,
        )
    )
    with engine().connect() as connection:
        principal = connection.execute(query).one_or_none()
    if principal is None:
        raise unauthorized()
    return Actor(
        id=principal.id,
        workspace_id=principal.workspace_id,
        workspace_name=principal.name,
        currency=principal.currency,
        timezone=principal.timezone,
        kind=kind,
        role=principal.role,
        sales_actor_id=principal.sales_actor_id,
        scopes=frozenset(scope.split()),
    )


def authenticated_actor(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Actor:
    if credentials is None:
        raise unauthorized()
    return actor_for_token(credentials.credentials)


def check_permission(actor: Actor, permission: str, kind: Kind | None = None) -> None:
    if permission not in actor.permissions or (kind is not None and actor.kind != kind):
        raise HTTPException(403, "Permission denied")


def require(permission: str, kind: Kind = "human") -> Callable[..., Actor]:
    def authorize(actor: Annotated[Actor, Depends(authenticated_actor)]) -> Actor:
        check_permission(actor, permission, kind)
        return actor

    return authorize


def lead_scope(actor: Actor) -> sa.ColumnElement[bool]:
    from app.tables import leads

    workspace = leads.c.workspace_id == actor.workspace_id
    if actor.role in ASSIGNED_ROLES:
        if actor.sales_actor_id is None:
            return sa.false()
        return sa.and_(workspace, leads.c.owner_actor_id == actor.sales_actor_id)
    return workspace
