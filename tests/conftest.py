"""Shared test fixtures.

Integration tests exercise service logic against a real (SQLite) database so the
persistence and transactional-outbox paths are actually executed, without requiring the
Docker infrastructure.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from aerotrace_shared.db import Base


@pytest_asyncio.fixture
async def engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}"
    async_engine = create_async_engine(url)
    async with async_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    try:
        yield async_engine
    finally:
        await async_engine.dispose()


@pytest_asyncio.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
