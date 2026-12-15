"""Consumer-side idempotency.

Duplicate events must not duplicate business effects. A consumer records the
``event_id`` it handled in the SAME transaction as the effect it produced, so an
at-least-once redelivery becomes a no-op.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Uuid, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from aerotrace_events import EventEnvelope

from .db import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ProcessedEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only record of events this service has already applied."""

    __tablename__ = "processed_events"

    event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, unique=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    event_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    partition: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    handler: Mapped[str] = mapped_column(String(120), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


async def already_processed(session: AsyncSession, event_id: uuid.UUID) -> bool:
    """True when this consumer already applied the given event."""
    result = await session.execute(
        select(ProcessedEvent.id).where(ProcessedEvent.event_id == event_id).limit(1)
    )
    return result.scalar_one_or_none() is not None


def record_processed(
    session: AsyncSession,
    envelope: EventEnvelope,
    *,
    topic: str,
    partition: int | None = None,
    offset: int | None = None,
    handler: str,
) -> ProcessedEvent:
    """Stage the dedupe row in the caller's transaction."""
    row = ProcessedEvent(
        event_id=envelope.event_id,
        event_type=envelope.event_type,
        event_version=envelope.event_version,
        topic=topic,
        partition=partition,
        offset=offset,
        handler=handler,
        processed_at=utcnow(),
    )
    session.add(row)
    return row
