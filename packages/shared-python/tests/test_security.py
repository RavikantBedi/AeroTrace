"""JWT / RBAC helper tests."""

from __future__ import annotations

import pytest

from aerotrace_shared.errors import UnauthorizedError
from aerotrace_shared.security import (
    TokenAuthenticator,
    decode_access_token,
    encode_access_token,
    generate_rsa_key_pair,
    permissions_for_roles,
    public_jwk,
)

_ISSUER = "http://localhost:8001"
_AUDIENCE = "aerotrace"


def _token(ttl: int = 60) -> tuple[bytes, str]:
    private_pem, public_pem = generate_rsa_key_pair()
    token = encode_access_token(
        private_key_pem=private_pem,
        issuer=_ISSUER,
        audience=_AUDIENCE,
        subject="user-1",
        roles=["ADMIN"],
        permissions=permissions_for_roles(["ADMIN"]),
        ttl_seconds=ttl,
        key_id="test-key",
        email="admin@aerotrace.local",
    )
    return public_pem, token


def test_roundtrip_claims() -> None:
    public_pem, token = _token()
    claims = decode_access_token(token, key=public_pem, issuer=_ISSUER, audience=_AUDIENCE)
    assert claims.sub == "user-1"
    assert claims.roles == ["ADMIN"]
    assert claims.email == "admin@aerotrace.local"


def test_wrong_audience_rejected() -> None:
    public_pem, token = _token()
    with pytest.raises(UnauthorizedError):
        decode_access_token(token, key=public_pem, issuer=_ISSUER, audience="someone-else")


def test_expired_token_rejected() -> None:
    public_pem, token = _token(ttl=-1)
    with pytest.raises(UnauthorizedError):
        decode_access_token(token, key=public_pem, issuer=_ISSUER, audience=_AUDIENCE)


def test_public_jwk_shape() -> None:
    private_pem, _ = generate_rsa_key_pair()
    jwk = public_jwk(private_pem, "test-key")
    assert jwk["kty"] == "RSA"
    assert jwk["kid"] == "test-key"
    assert jwk["alg"] == "RS256"


def test_permissions_for_roles() -> None:
    assert permissions_for_roles(["ADMIN"]) == ["*"]
    assert "vehicle:read" in permissions_for_roles(["viewer"])
    assert permissions_for_roles(["unknown-role"]) == []


@pytest.mark.asyncio
async def test_authenticator_with_local_key() -> None:
    public_pem, token = _token()
    authenticator = TokenAuthenticator(
        issuer=_ISSUER, audience=_AUDIENCE, public_key_pem=public_pem
    )
    claims = await authenticator.authenticate(token)
    assert claims.sub == "user-1"


@pytest.mark.asyncio
async def test_authenticator_rejects_garbage() -> None:
    public_pem, _ = _token()
    authenticator = TokenAuthenticator(
        issuer=_ISSUER, audience=_AUDIENCE, public_key_pem=public_pem
    )
    with pytest.raises(UnauthorizedError):
        await authenticator.authenticate("not-a-jwt")
