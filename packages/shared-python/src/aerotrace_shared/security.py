"""JWT authentication, JWKS resolution, and RBAC helpers.

Identity issues RS256 access tokens; services validate them locally against the public
key, and the gateway validates them against the identity JWKS endpoint. No service
trusts the network: every protected request carries a verified token (ADR-0003/0010).
"""

from __future__ import annotations

import base64
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, Request
from jwt.algorithms import RSAAlgorithm
from pydantic import BaseModel, Field

from .errors import ForbiddenError, ServiceUnavailableError, UnauthorizedError
from .logging import user_id_var

# --- roles and permissions -------------------------------------------------
# Permissions are derived from roles in Phase 0 (documented in DECISIONS.md).
ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "ADMIN": ("*",),
    "ENGINEER": (
        "vehicle:read",
        "vehicle:write",
        "part:read",
        "part:write",
        "bom:read",
        "bom:write",
        "supplier:read",
        "supplier:write",
        "audit:read",
        "system:read",
    ),
    "TEST_ENGINEER": (
        "vehicle:read",
        "part:read",
        "bom:read",
        "supplier:read",
        "audit:read",
        "system:read",
    ),
    "PILOT": ("vehicle:read", "part:read", "system:read"),
    "PRODUCTION": (
        "vehicle:read",
        "vehicle:write",
        "part:read",
        "part:write",
        "bom:read",
        "bom:write",
        "supplier:read",
        "system:read",
    ),
    "QUALITY": (
        "vehicle:read",
        "part:read",
        "bom:read",
        "supplier:read",
        "audit:read",
        "system:read",
    ),
    "MANAGER": (
        "vehicle:read",
        "part:read",
        "bom:read",
        "supplier:read",
        "audit:read",
        "system:read",
    ),
    "ANALYST": (
        "vehicle:read",
        "part:read",
        "bom:read",
        "supplier:read",
        "audit:read",
        "system:read",
    ),
    "VIEWER": ("vehicle:read", "part:read", "bom:read", "supplier:read", "system:read"),
}


ENGINEERING_WRITERS = {
    "test": {"TEST_ENGINEER", "ENGINEER"},
    "flight": {"PILOT", "TEST_ENGINEER", "ENGINEER"},
    "telemetry": {"PILOT", "TEST_ENGINEER", "ENGINEER", "ANALYST"},
    "issue": {"ENGINEER", "TEST_ENGINEER", "QUALITY"},
    "production": {"PRODUCTION", "QUALITY"},
    "report": {"ENGINEER", "TEST_ENGINEER", "ANALYST", "QUALITY", "MANAGER"},
    "simulator": {"ENGINEER", "TEST_ENGINEER"},
    "ai": {"ENGINEER", "ANALYST", "QUALITY"},
}
for _role, _permissions in ROLE_PERMISSIONS.items():
    if _role != "ADMIN":
        ROLE_PERMISSIONS[_role] = (
            *_permissions,
            "engineering:read",
            *(f"{domain}:manage" for domain, writers in ENGINEERING_WRITERS.items() if _role in writers),
            *(("engineering:approve",) if _role == "QUALITY" else ()),
        )


def permissions_for_roles(roles: list[str]) -> list[str]:
    """Expand a role list into a sorted, de-duplicated permission list."""
    permissions: set[str] = set()
    for role in roles:
        permissions.update(ROLE_PERMISSIONS.get(role.upper(), ()))
    return sorted(permissions)


# --- token model -----------------------------------------------------------


class AccessTokenClaims(BaseModel):
    """Verified access-token claims."""

    sub: str
    iss: str
    aud: str
    exp: int
    iat: int
    jti: str | None = None
    roles: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    email: str | None = None
    token_type: str = "access"  # noqa: S105 - JWT claim name, not a credential


# --- key material ----------------------------------------------------------


def generate_rsa_key_pair(bits: int = 2048) -> tuple[bytes, bytes]:
    """Generate an RSA key pair as ``(private_pem, public_pem)``."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def load_key_bytes(path: str | Any) -> bytes:
    """Read a PEM file from disk."""
    from pathlib import Path

    return Path(path).read_bytes()


def _b64u(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def public_jwk(private_key_pem: bytes, kid: str) -> dict[str, str]:
    """Build the public JWK for a private key (used by the JWKS endpoint)."""
    key = serialization.load_pem_private_key(private_key_pem, password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("expected an RSA private key")
    numbers = key.public_key().public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64u(numbers.n),
        "e": _b64u(numbers.e),
    }


# --- encode / decode -------------------------------------------------------


def encode_access_token(
    *,
    private_key_pem: bytes,
    issuer: str,
    audience: str,
    subject: str,
    roles: list[str],
    permissions: list[str],
    ttl_seconds: int,
    key_id: str,
    email: str | None = None,
    token_type: str = "access",  # noqa: S107 - JWT claim name, not a credential
    jti: str | None = None,
) -> str:
    """Encode a signed RS256 access token."""
    issued_at = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "iss": issuer,
        "aud": audience,
        "iat": issued_at,
        "exp": issued_at + timedelta(seconds=ttl_seconds),
        "jti": jti or str(uuid.uuid4()),
        "roles": list(roles),
        "permissions": list(permissions),
        "token_type": token_type,
    }
    if email is not None:
        payload["email"] = email
    return jwt.encode(payload, private_key_pem, algorithm="RS256", headers={"kid": key_id})


def decode_access_token(
    token: str,
    *,
    key: bytes | Any,
    issuer: str,
    audience: str,
    algorithms: tuple[str, ...] = ("RS256",),
) -> AccessTokenClaims:
    """Verify and decode an access token, raising ``UnauthorizedError`` on failure."""
    try:
        payload = jwt.decode(
            token,
            key=key,
            algorithms=list(algorithms),
            issuer=issuer,
            audience=audience,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired token") from exc
    return AccessTokenClaims.model_validate(payload)


def _kid_from_token(token: str) -> str | None:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Malformed token header") from exc
    kid = header.get("kid")
    return str(kid) if kid else None


# --- authenticator ---------------------------------------------------------


class TokenAuthenticator:
    """Validate access tokens using a local public key or a remote JWKS endpoint."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        public_key_pem: bytes | None = None,
        jwks_url: str | None = None,
        jwks_ttl_seconds: int = 300,
        algorithms: tuple[str, ...] = ("RS256",),
    ) -> None:
        if public_key_pem is None and jwks_url is None:
            raise ValueError("TokenAuthenticator needs a public key or a JWKS URL")
        self._issuer = issuer
        self._audience = audience
        self._public_key_pem = public_key_pem
        self._jwks_url = jwks_url
        self._jwks_ttl_seconds = jwks_ttl_seconds
        self._algorithms = algorithms
        self._jwks: dict[str, Any] = {}
        self._jwks_fetched_at = 0.0

    async def authenticate(self, token: str) -> AccessTokenClaims:
        if self._public_key_pem is not None:
            return decode_access_token(
                token,
                key=self._public_key_pem,
                issuer=self._issuer,
                audience=self._audience,
                algorithms=self._algorithms,
            )
        assert self._jwks_url is not None
        kid = _kid_from_token(token)
        key = await self._resolve_jwks_key(kid)
        return decode_access_token(
            token,
            key=key,
            issuer=self._issuer,
            audience=self._audience,
            algorithms=self._algorithms,
        )

    async def _resolve_jwks_key(self, kid: str | None) -> Any:
        now = time.monotonic()
        if not self._jwks or (now - self._jwks_fetched_at) > self._jwks_ttl_seconds:
            await self._refresh_jwks()
        jwk = self._jwks.get(kid) if kid else next(iter(self._jwks.values()), None)
        if jwk is None:
            raise UnauthorizedError("Token signed by an unknown key")
        return RSAAlgorithm.from_jwk(json.dumps(jwk))

    async def _refresh_jwks(self) -> None:
        assert self._jwks_url is not None
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(self._jwks_url)
                response.raise_for_status()
                document = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ServiceUnavailableError("Unable to load signing keys") from exc
        keys = {
            str(key["kid"]): key
            for key in document.get("keys", [])
            if isinstance(key, dict) and key.get("kid")
        }
        if not keys:
            raise ServiceUnavailableError("Signing key set is empty")
        self._jwks = keys
        self._jwks_fetched_at = time.monotonic()


# --- FastAPI dependencies --------------------------------------------------


async def get_current_claims(request: Request) -> AccessTokenClaims:
    """Extract and verify the bearer token, returning its claims."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise UnauthorizedError("Missing bearer token")
    token = header.split(" ", 1)[1].strip()
    authenticator: TokenAuthenticator = request.app.state.authenticator
    claims = await authenticator.authenticate(token)
    user_id_var.set(claims.sub)
    return claims


def require_roles(*roles: str) -> Callable[..., Awaitable[AccessTokenClaims]]:
    """Dependency factory enforcing at least one of the given roles."""
    required = set(roles)

    async def dependency(claims: AccessTokenClaims = Depends(get_current_claims)) -> AccessTokenClaims:
        if not required or "*" in claims.permissions or required.intersection(claims.roles):
            return claims
        raise ForbiddenError("Insufficient role for this operation")

    return dependency


def require_permissions(*permissions: str) -> Callable[..., Awaitable[AccessTokenClaims]]:
    """Dependency factory enforcing that all given permissions are held."""
    required = set(permissions)

    async def dependency(claims: AccessTokenClaims = Depends(get_current_claims)) -> AccessTokenClaims:
        held = set(claims.permissions)
        if not required or "*" in held or required.issubset(held):
            return claims
        raise ForbiddenError("Insufficient permission for this operation")

    return dependency
