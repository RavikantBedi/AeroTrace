"""Identity authentication and token issuance, against a real database."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aerotrace_identity.models import User
from aerotrace_identity.service import AuthService
from aerotrace_identity.settings import IdentitySettings
from aerotrace_shared.outbox import OutboxEvent
from aerotrace_shared.security import decode_access_token, generate_rsa_key_pair

_ISSUER = "http://localhost:8001"
_ADMIN_PASSWORD = "ChangeMe-Admin-123!"


def _settings(tmp_path: Path) -> tuple[IdentitySettings, bytes]:
    private_pem, public_pem = generate_rsa_key_pair()
    private_path = tmp_path / "jwt_private.pem"
    public_path = tmp_path / "jwt_public.pem"
    private_path.write_bytes(private_pem)
    public_path.write_bytes(public_pem)
    settings = IdentitySettings(
        jwt_private_key_path=private_path,
        jwt_public_key_path=public_path,
        jwt_issuer=_ISSUER,
        jwt_audience="aerotrace",
        bootstrap_admin_email="admin@aerotrace.local",
        bootstrap_admin_password=_ADMIN_PASSWORD,
    )
    return settings, public_pem


@pytest.mark.asyncio
async def test_bootstrap_login_and_issue_tokens(
    session_factory: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    settings, public_pem = _settings(tmp_path)
    auth = AuthService(settings)

    async with session_factory() as session:
        await auth.bootstrap(session)
        user = await auth.authenticate(
            session, email="admin@aerotrace.local", password=_ADMIN_PASSWORD
        )
        assert user is not None
        pair = await auth.issue_tokens(session, user)

    claims = decode_access_token(
        pair.access_token, key=public_pem, issuer=_ISSUER, audience="aerotrace"
    )
    assert "ADMIN" in claims.roles
    assert "*" in claims.permissions
    assert claims.email == "admin@aerotrace.local"


@pytest.mark.asyncio
async def test_wrong_password_is_rejected_and_audited(
    session_factory: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    settings, _ = _settings(tmp_path)
    auth = AuthService(settings)

    async with session_factory() as session:
        await auth.bootstrap(session)
        assert await auth.authenticate(session, email="admin@aerotrace.local", password="wrong") is None
        failed = (
            await session.execute(
                select(func.count()).select_from(OutboxEvent).where(
                    OutboxEvent.event_type == "identity.user.login_failed"
                )
            )
        ).scalar_one()
    assert failed == 1


@pytest.mark.asyncio
async def test_refresh_token_rotates(
    session_factory: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    settings, _ = _settings(tmp_path)
    auth = AuthService(settings)

    async with session_factory() as session:
        await auth.bootstrap(session)
        user = await auth.authenticate(
            session, email="admin@aerotrace.local", password=_ADMIN_PASSWORD
        )
        assert user is not None
        pair = await auth.issue_tokens(session, user)
        assert pair.refresh_token is not None
        rotated = await auth.refresh(session, refresh_token=pair.refresh_token)
        assert rotated.refresh_token != pair.refresh_token

    async with session_factory() as session:
        with pytest.raises(ValueError):
            await auth.refresh(session, refresh_token=pair.refresh_token)  # reuse rejected


@pytest.mark.asyncio
async def test_create_user(session_factory: async_sessionmaker[AsyncSession], tmp_path: Path) -> None:
    settings, _ = _settings(tmp_path)
    auth = AuthService(settings)

    async with session_factory() as session:
        await auth.bootstrap(session)
        user = await auth.create_user(
            session,
            email="engineer@aerotrace.local",
            full_name="Test Engineer",
            password="Engineer-Pass-123",
            role_names=["ENGINEER"],
        )
        assert user.email == "engineer@aerotrace.local"

    async with session_factory() as session:
        count = (await session.execute(select(func.count()).select_from(User))).scalar_one()
    assert count == 2
