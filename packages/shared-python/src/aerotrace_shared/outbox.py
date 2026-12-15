"""Transactional outbox: the reliability foundation of the event backbone.

A business change and its event are written in ONE database transaction. A background
publisher then moves committed outbox rows to the broker. This gives at-least-once
delivery without a distributed transaction; consumers therefore must be idempotent
(see :mod:`aerotrace_shared.idempotency`).
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import DateTime, Integer, String, Text, Uuid, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from aerotrace_events import EventEnvelope

from .config import ServiceSettings
from .db import Base, JsonType, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from .logging import correlation_id_var, get_logger
from .observability import OUTBOX_FAILED_TOTAL, OUTBOX_PUBLISHED_TOTAL

logger = get_logger(__name__)


class Producer(Protocol):
    """Minimal producer contract the outbox publisher depends on."""

    async def send(
        self,
        *,
        topic: str,
        key: bytes | None,
        value: bytes,
        headers: list[tuple[str, bytes]],
    ) -> None: ...


class OutboxEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One pending or published domain event, owned by the producing service's database."""

    __tablename__ = "outbox_events"

    event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, unique=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    event_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    producer: Mapped[str] = mapped_column(String(80), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    partition_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    causation_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict)
    headers: Mapped[dict[str, str]] = mapped_column(JsonType, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


def add_event(
    session: AsyncSession,
    envelope: EventEnvelope,
    *,
    topic: str,
    partition_key: str | None = None,
    headers: dict[str, str] | None = None,
) -> OutboxEvent:
    """Stage an event in the caller's current transaction.

    The caller MUST commit the transaction that also contains the business change; that
    is what makes the write and the event atomic.
    """
    payload = envelope.model_dump(mode="json")["payload"]
    request_correlation: str | None = correlation_id_var.get()
    if request_correlation == "-":
        request_correlation = None
    row = OutboxEvent(
        event_id=envelope.event_id,
        event_type=envelope.event_type,
        event_version=envelope.event_version,
        producer=envelope.producer,
        topic=topic,
        partition_key=partition_key,
        correlation_id=envelope.correlation_id or (request_correlation[:128] if request_correlation else None),
        causation_id=envelope.causation_id,
        payload=payload,
        headers=headers or {},
        occurred_at=envelope.timestamp,
        next_attempt_at=envelope.timestamp,
        attempts=0,
    )
    session.add(row)
    return row


def _to_envelope(row: OutboxEvent) -> EventEnvelope:
    return EventEnvelope(
        event_id=row.event_id,
        event_type=row.event_type,
        event_version=row.event_version,
        timestamp=row.occurred_at,
        producer=row.producer,
        correlation_id=row.correlation_id,
        causation_id=row.causation_id,
        payload=row.payload or {},
    )


async def pending_count(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Number of outbox rows still waiting for publication (failed rows excluded)."""
    async with session_factory() as session:
        result = await session.execute(
            select(func.count())
            .select_from(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None), OutboxEvent.failed_at.is_(None))
        )
        return int(result.scalar_one())


class OutboxPublisher:
    """Poll committed outbox rows and publish them, with bounded retries and backoff."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        producer: Producer,
        settings: ServiceSettings,
    ) -> None:
        self._session_factory = session_factory
        self._producer = producer
        self._batch_size = settings.outbox_batch_size
        self._max_attempts = settings.outbox_max_attempts
        self._max_backoff = settings.outbox_max_backoff_seconds
        self._poll_interval = settings.outbox_poll_interval_seconds
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._published_since_log = 0

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._task = asyncio.create_task(self.run(), name="outbox-publisher")

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10)
            except TimeoutError:
                self._task.cancel()
            finally:
                self._task = None

    async def run(self) -> None:
        logger.info("outbox publisher started")
        while not self._stop.is_set():
            try:
                published = await self.publish_pending()
                if published:
                    self._published_since_log += published
            except Exception:  # pragma: no cover - loop must survive transient DB/network errors
                logger.exception("outbox publisher iteration failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._poll_interval)
            except TimeoutError:
                continue
        logger.info(
            "outbox publisher stopped", extra={"published_total": self._published_since_log}
        )

    async def publish_pending(self) -> int:
        """Publish one batch. Returns the number of rows successfully published."""
        published = 0
        now = utcnow()
        async with self._session_factory() as session:
            async with session.begin():
                rows = (
                    await session.execute(
                        select(OutboxEvent)
                        .where(
                            OutboxEvent.published_at.is_(None),
                            OutboxEvent.failed_at.is_(None),
                            OutboxEvent.next_attempt_at <= now,
                        )
                        .order_by(OutboxEvent.occurred_at)
                        .limit(self._batch_size)
                        .with_for_update(skip_locked=True)
                    )
                ).scalars().all()

                for row in rows:
                    envelope = _to_envelope(row)
                    key = row.partition_key.encode("utf-8") if row.partition_key else None
                    try:
                        await self._producer.send(
                            topic=row.topic,
                            key=key,
                            value=envelope.to_bytes(),
                            headers=[
                                ("event_type", row.event_type.encode()),
                                ("event_version", str(row.event_version).encode()),
                                ("producer", row.producer.encode()),
                                *(
                                    [("correlation_id", row.correlation_id.encode())]
                                    if row.correlation_id
                                    else []
                                ),
                            ],
                        )
                        row.published_at = utcnow()
                        row.attempts += 1
                        published += 1
                        OUTBOX_PUBLISHED_TOTAL.labels(event_type=row.event_type).inc()
                    except Exception as exc:
                        row.attempts += 1
                        row.last_error = str(exc)[:1000]
                        if row.attempts >= self._max_attempts:
                            row.failed_at = utcnow()
                            OUTBOX_FAILED_TOTAL.labels(event_type=row.event_type).inc()
                            logger.error(
                                "outbox event permanently failed",
                                extra={
                                    "event_type": row.event_type,
                                    "event_id": str(row.event_id),
                                    "attempts": row.attempts,
                                },
                            )
                        else:
                            backoff = min(2**row.attempts, self._max_backoff)
                            row.next_attempt_at = utcnow() + timedelta(seconds=backoff)
                            logger.warning(
                                "outbox publish attempt failed; will retry",
                                extra={
                                    "event_type": row.event_type,
                                    "event_id": str(row.event_id),
                                    "attempts": row.attempts,
                                    "backoff_seconds": backoff,
                                    "error": row.last_error,
                                },
                            )
        return published
