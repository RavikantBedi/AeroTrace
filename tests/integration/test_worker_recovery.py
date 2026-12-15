"""Storage failures must not leave report jobs partially committed."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from aerotrace_operations import store, workers
from aerotrace_shared.outbox import OutboxEvent


async def test_report_retry_bound(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(store.env, "REPORT_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    database = store.Database("report")
    monkeypatch.setitem(store.databases, "report", database)
    failure = AsyncMock(side_effect=OSError("simulated private storage detail"))
    monkeypatch.setattr(workers, "generate", failure)
    try:
        async with database.engine.begin() as connection:
            for table in (store.Record.__tablename__, OutboxEvent.__tablename__):
                await connection.run_sync(store.Base.metadata.tables[table].create)
        job = await database.create(store.record("report", {}, "QUEUED"), "requested", str(uuid4()))
        for attempt in range(1, 4):
            assert not await workers.step("report")
            result = await database.get("report", job["id"])
            assert result["attempts"] == attempt
            assert result["state"] == ("FAILED" if attempt == 3 else "QUEUED")
            assert "private" not in str(result)
        assert not await workers.step("report")
        assert failure.await_count == 3
        async with database.sessions() as session:
            assert await session.scalar(select(func.count()).select_from(OutboxEvent)) == 2
    finally:
        await database.engine.dispose()
