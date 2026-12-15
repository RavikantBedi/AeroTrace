"""Data access for the identity service. No commit happens here; callers own the transaction."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import RefreshToken, Role, ServiceClient, User, UserRole


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(select(User).where(func.lower(User.email) == email.lower()))
    return result.scalar_one_or_none()


async def get_user_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def list_users(session: AsyncSession, *, limit: int, offset: int) -> tuple[list[User], int]:
    total = int((await session.execute(select(func.count()).select_from(User))).scalar_one())
    result = await session.execute(
        select(User).order_by(User.created_at).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), total


async def get_role_by_name(session: AsyncSession, name: str) -> Role | None:
    result = await session.execute(select(Role).where(Role.name == name.upper()))
    return result.scalar_one_or_none()


async def ensure_role(session: AsyncSession, name: str, description: str = "") -> Role:
    role = await get_role_by_name(session, name)
    if role is None:
        role = Role(name=name.upper(), description=description)
        session.add(role)
        await session.flush()
    return role


async def list_roles(session: AsyncSession) -> list[Role]:
    result = await session.execute(select(Role).order_by(Role.name))
    return list(result.scalars().all())


async def create_user(
    session: AsyncSession,
    *,
    email: str,
    full_name: str,
    hashed_password: str,
    role_names: list[str],
    is_superuser: bool = False,
) -> User:
    user = User(
        email=email.lower(),
        full_name=full_name,
        hashed_password=hashed_password,
        is_superuser=is_superuser,
    )
    session.add(user)
    await session.flush()
    await set_user_roles(session, user, role_names)
    return user


async def set_user_roles(session: AsyncSession, user: User, role_names: list[str]) -> None:
    """Replace the user's role set. Avoids lazy-loading the relationship in async code."""
    wanted = {name.upper() for name in role_names if name}
    existing = await session.execute(select(UserRole).where(UserRole.user_id == user.id))
    for link in existing.scalars().all():
        await session.delete(link)
    await session.flush()
    for name in wanted:
        role = await ensure_role(session, name)
        session.add(UserRole(user_id=user.id, role_id=role.id))
    await session.flush()
    await session.refresh(user, attribute_names=["roles"])


async def create_refresh_token(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    token_hash: str,
    expires_at: datetime,
) -> RefreshToken:
    record = RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
    session.add(record)
    await session.flush()
    return record


async def get_refresh_token(session: AsyncSession, token_hash: str) -> RefreshToken | None:
    result = await session.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def get_service_client(session: AsyncSession, client_id: str) -> ServiceClient | None:
    result = await session.execute(
        select(ServiceClient).where(ServiceClient.client_id == client_id)
    )
    return result.scalar_one_or_none()


async def upsert_service_client(
    session: AsyncSession, *, client_id: str, hashed_secret: str, roles: list[str]
) -> ServiceClient:
    client = await get_service_client(session, client_id)
    if client is None:
        client = ServiceClient(client_id=client_id, hashed_secret=hashed_secret, roles=roles)
        session.add(client)
        await session.flush()
    return client
