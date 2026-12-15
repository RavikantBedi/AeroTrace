"""Async SQLAlchemy plumbing shared by services.

Rules enforced here: UUID primary keys, timezone-aware timestamps, one engine per
service process, no cross-service engine reuse, explicit connection-pool limits.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, MetaData, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import ServiceSettings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base for service-owned models. Tables never cross service boundaries."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# JSONB on PostgreSQL, plain JSON elsewhere (SQLite in unit tests).
JsonType = JSON().with_variant(JSONB(), "postgresql")


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


def utcnow() -> datetime:
    """Timezone-aware UTC now. Use this rather than naive ``datetime.utcnow()``."""
    return datetime.now(UTC)


def build_engine(settings: ServiceSettings) -> AsyncEngine:
    """Create the service's async engine with explicit pool limits."""
    if not settings.database_url:
        raise RuntimeError(
            f"{settings.service_name}: database URL is empty. Set the service-specific "
            "DATABASE_URL (see .env.example) before starting."
        )
    is_sqlite = settings.database_url.startswith("sqlite")
    kwargs: dict[str, Any] = {
        "echo": settings.db_echo,
        "pool_pre_ping": True,
        "future": True,
    }
    if not is_sqlite:
        kwargs.update(
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout_seconds,
            pool_recycle=settings.db_pool_recycle_seconds,
        )
    return create_async_engine(settings.database_url, **kwargs)


def build_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Session factory: objects stay usable after commit (commit in the service layer)."""
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


async def ping_database(engine: AsyncEngine) -> bool:
    """Readiness probe: execute a trivial query and report success."""
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@dataclass(slots=True)
class Page[T]:
    """Offset pagination response used by every list endpoint."""

    items: list[T] = field(default_factory=list)
    total: int = 0
    limit: int = 20
    offset: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"items": self.items, "total": self.total, "limit": self.limit, "offset": self.offset}


def clamp_pagination(limit: int, offset: int, *, max_limit: int = 100) -> tuple[int, int]:
    """Clamp client pagination input to safe bounds."""
    safe_limit = max(1, min(limit, max_limit))
    safe_offset = max(0, offset)
    return safe_limit, safe_offset


async def session_dependency(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session that rolls back on failure."""
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
