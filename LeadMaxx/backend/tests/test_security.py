from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from app import security
from app.security import Actor, check_permission

ISSUER = "https://identity.example/realms/leadmaxx"


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def claims(monkeypatch, signing_key):
    now = datetime.now(UTC)
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_JWKS_URL", "https://identity.example/certs")
    monkeypatch.setattr(
        security,
        "keyset",
        lambda _: SimpleNamespace(
            get_signing_key_from_jwt=lambda _: SimpleNamespace(
                key=signing_key.public_key()
            )
        ),
    )
    return {
        "iss": ISSUER,
        "aud": "leadmaxx-api",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "sub": "a-stable-subject",
    }


def test_valid_signed_token(claims, signing_key):
    token = jwt.encode(claims, signing_key, algorithm="RS256")
    assert security.verified_claims(token)["sub"] == claims["sub"]


@pytest.mark.parametrize("claim", ["iss", "aud", "exp", "nbf"])
def test_invalid_claim_denied(claims, signing_key, claim):
    invalid = {
        "iss": "https://other.example/",
        "aud": "another-resource",
        "exp": datetime.now(UTC) - timedelta(seconds=1),
        "nbf": datetime.now(UTC) + timedelta(minutes=2),
    }
    token = jwt.encode(
        {**claims, claim: invalid[claim]}, signing_key, algorithm="RS256"
    )
    with pytest.raises(HTTPException) as error:
        security.verified_claims(token)
    assert error.value.status_code == 401


def test_untrusted_signing_key_denied(claims):
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(claims, other_key, algorithm="RS256")
    with pytest.raises(HTTPException) as error:
        security.verified_claims(token)
    assert error.value.status_code == 401


def test_agent_requires_scope_and_role_permission():
    actor = Actor(
        id=UUID(int=1),
        workspace_id=UUID(int=2),
        workspace_name="Demo",
        currency="INR",
        timezone="UTC",
        kind="agent",
        role="analytics_agent",
        sales_actor_id=None,
        scopes=frozenset({"leads:read", "crm:write"}),
    )
    check_permission(actor, "leads:read", "agent")
    for permission in ("crm:write", "planner:read"):
        with pytest.raises(HTTPException) as error:
            check_permission(actor, permission, "agent")
        assert error.value.status_code == 403
