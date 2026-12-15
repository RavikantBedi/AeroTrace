"""Identity HTTP surface: OAuth2 token endpoint, OIDC discovery, auth and admin routes."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Form, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_shared.db import clamp_pagination
from aerotrace_shared.errors import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    UnauthorizedError,
)
from aerotrace_shared.security import (
    AccessTokenClaims,
    get_current_claims,
    permissions_for_roles,
    require_roles,
)

from . import repository as repo
from .service import AuthService

router = APIRouter()


# --- dependencies ----------------------------------------------------------


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_auth(request: Request) -> AuthService:
    return request.app.state.auth_service


# --- request models --------------------------------------------------------


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


class CreateUserRequest(BaseModel):
    email: str
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=200)
    roles: list[str] = Field(default_factory=lambda: ["VIEWER"])


def _token_response(pair: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "access_token": pair.access_token,
        "token_type": "bearer",
        "expires_in": pair.expires_in,
        "scope": pair.scope,
    }
    if pair.refresh_token is not None:
        body["refresh_token"] = pair.refresh_token
    return body


# --- OAuth2 / OIDC ---------------------------------------------------------


@router.post("/oauth2/token", tags=["oauth2"])
async def oauth2_token(
    request: Request,
    grant_type: str = Form(...),
    username: str | None = Form(default=None),
    password: str | None = Form(default=None),
    refresh_token: str | None = Form(default=None),
    client_id: str | None = Form(default=None),
    client_secret: str | None = Form(default=None),
    session: AsyncSession = Depends(get_session),
    auth: AuthService = Depends(get_auth),
) -> dict[str, Any]:
    """Token endpoint supporting the password, refresh_token and client_credentials grants."""
    client_host = request.client.host if request.client else None
    try:
        if grant_type == "password":
            user = await auth.authenticate(
                session, email=username or "", password=password or "", ip_address=client_host
            )
            if user is None:
                raise UnauthorizedError("Invalid credentials")
            pair = await auth.issue_tokens(session, user)
        elif grant_type == "refresh_token":
            if not refresh_token:
                raise BadRequestError("refresh_token is required")
            pair = await auth.refresh(session, refresh_token=refresh_token)
        elif grant_type == "client_credentials":
            pair = await auth.client_credentials(
                session, client_id=client_id or "", client_secret=client_secret or ""
            )
        else:
            raise BadRequestError(f"Unsupported grant_type: {grant_type}")
    except ValueError as exc:
        raise UnauthorizedError("Invalid grant") from exc
    return _token_response(pair)


@router.get("/.well-known/jwks.json", tags=["oidc"])
async def jwks(request: Request) -> dict[str, Any]:
    # Precomputed at startup so no blocking key-file read happens per request.
    return request.app.state.jwks


@router.get("/.well-known/openid-configuration", tags=["oidc"])
async def openid_configuration(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    issuer = settings.jwt_issuer.rstrip("/")
    return {
        "issuer": issuer,
        "jwks_uri": f"{issuer}/.well-known/jwks.json",
        "token_endpoint": f"{issuer}/oauth2/token",
        "userinfo_endpoint": f"{issuer}/api/v1/auth/me",
        "response_types_supported": ["token"],
        "grant_types_supported": ["password", "refresh_token", "client_credentials"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "subject_types_supported": ["public"],
        "token_endpoint_auth_methods_supported": ["client_secret_post"],
    }


# --- auth routes -----------------------------------------------------------


@router.post("/api/v1/auth/login", tags=["auth"])
async def login(
    payload: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    auth: AuthService = Depends(get_auth),
) -> dict[str, Any]:
    client_host = request.client.host if request.client else None
    user = await auth.authenticate(
        session, email=payload.email, password=payload.password, ip_address=client_host
    )
    if user is None:
        raise UnauthorizedError("Invalid credentials")
    return _token_response(await auth.issue_tokens(session, user))


@router.post("/api/v1/auth/refresh", tags=["auth"])
async def refresh(
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_session),
    auth: AuthService = Depends(get_auth),
) -> dict[str, Any]:
    try:
        pair = await auth.refresh(session, refresh_token=payload.refresh_token)
    except ValueError as exc:
        raise UnauthorizedError("Invalid refresh token") from exc
    return _token_response(pair)


@router.post("/api/v1/auth/logout", status_code=204, tags=["auth"])
async def logout(
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_session),
    auth: AuthService = Depends(get_auth),
) -> None:
    await auth.revoke(session, refresh_token=payload.refresh_token)


@router.get("/api/v1/auth/me", tags=["auth"])
async def me(claims: AccessTokenClaims = Depends(get_current_claims)) -> dict[str, Any]:
    return {
        "user_id": claims.sub,
        "email": claims.email,
        "roles": claims.roles,
        "permissions": claims.permissions,
        "expires_at": claims.exp,
    }


@router.post("/api/v1/auth/change-password", status_code=204, tags=["auth"])
async def change_password(
    payload: ChangePasswordRequest,
    session: AsyncSession = Depends(get_session),
    auth: AuthService = Depends(get_auth),
    claims: AccessTokenClaims = Depends(get_current_claims),
) -> None:
    import uuid as _uuid

    try:
        user_id = _uuid.UUID(claims.sub)
    except ValueError as exc:
        raise BadRequestError("Token subject is not a user id") from exc
    user = await repo.get_user_by_id(session, user_id)
    if user is None:
        raise NotFoundError("User not found")
    try:
        await auth.change_password(
            session,
            user=user,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
    except ValueError as exc:
        raise UnauthorizedError("Current password is incorrect") from exc


# --- admin routes ----------------------------------------------------------


@router.get("/api/v1/users", tags=["admin"])
async def list_users(
    limit: int = 20,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
    _: AccessTokenClaims = Depends(require_roles("ADMIN")),
) -> dict[str, Any]:
    safe_limit, safe_offset = clamp_pagination(limit, offset)
    users, total = await repo.list_users(session, limit=safe_limit, offset=safe_offset)
    return {
        "items": [
            {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "roles": user.role_names,
                "is_active": user.is_active,
            }
            for user in users
        ],
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
    }


@router.post("/api/v1/users", status_code=201, tags=["admin"])
async def create_user(
    payload: CreateUserRequest,
    session: AsyncSession = Depends(get_session),
    auth: AuthService = Depends(get_auth),
    _: AccessTokenClaims = Depends(require_roles("ADMIN")),
) -> dict[str, Any]:
    try:
        user = await auth.create_user(
            session,
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            role_names=payload.roles,
        )
    except ValueError as exc:
        raise ConflictError("User already exists") from exc
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "roles": user.role_names,
    }


@router.get("/api/v1/roles", tags=["admin"])
async def list_roles(
    session: AsyncSession = Depends(get_session),
    _: AccessTokenClaims = Depends(get_current_claims),
) -> dict[str, Any]:
    roles = await repo.list_roles(session)
    return {
        "items": [
            {
                "name": role.name,
                "description": role.description,
                "permissions": permissions_for_roles([role.name]),
            }
            for role in roles
        ]
    }
