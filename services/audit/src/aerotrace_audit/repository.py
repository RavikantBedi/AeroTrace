"""Audit read-model access."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import AuditEvent


async def list_events(
    session: AsyncSession,
    *,
    limit: int,
    offset: int,
    event_type: str | None = None,
) -> tuple[list[AuditEvent], int]:
    count_stmt = select(func.count()).select_from(AuditEvent)
    list_stmt = select(AuditEvent)
    if event_type:
        count_stmt = count_stmt.where(AuditEvent.source_event_type == event_type)
        list_stmt = list_stmt.where(AuditEvent.source_event_type == event_type)
    total = int((await session.execute(count_stmt)).scalar_one())
    result = await session.execute(
        list_stmt.order_by(AuditEvent.occurred_at.desc()).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), total
