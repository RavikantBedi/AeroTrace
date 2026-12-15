"""Kafka/Redpanda producer and consumer runtime.

The consumer enforces: manual commits, bounded in-memory retries with exponential
backoff, dead-letter routing, idempotency-friendly handler invocation, and consumer
lag reporting. Offsets are committed only after the handler transaction committed or
the event was parked in the DLQ.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient
from aiokafka.errors import KafkaError

from aerotrace_events import EventEnvelope, UnknownEventTypeError, dlq_topic

from .config import ServiceSettings
from .logging import correlation_id_var, get_logger
from .observability import (
    EVENTS_CONSUMED_TOTAL,
    EVENTS_DLQ_TOTAL,
    EVENTS_PUBLISHED_TOTAL,
    KAFKA_CONSUMER_LAG,
)

logger = get_logger(__name__)


class KafkaProducer:
    """Thin, retrying wrapper around the aiokafka producer."""

    def __init__(self, settings: ServiceSettings) -> None:
        self._settings = settings
        self._producer: AIOKafkaProducer | None = None
        self._started = False

    async def start(self) -> None:
        if self._started:
            return
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._settings.kafka_bootstrap_list,
            acks="all",
            enable_idempotence=True,
            retry_backoff_ms=self._settings.kafka_retry_backoff_ms,
            max_batch_size=16384,
            linger_ms=5,
        )
        await self._producer.start()
        self._started = True
        logger.info("kafka producer started", extra={"bootstrap": self._settings.kafka_bootstrap_servers})

    async def stop(self) -> None:
        if self._producer is not None and self._started:
            await self._producer.stop()
        self._producer = None
        self._started = False
        logger.info("kafka producer stopped")

    async def send(
        self,
        *,
        topic: str,
        key: bytes | None,
        value: bytes,
        headers: list[tuple[str, bytes]],
    ) -> None:
        if self._producer is None:
            raise KafkaError("producer is not started")
        await self._producer.send(topic=topic, key=key, value=value, headers=headers)

    async def send_envelope(self, envelope: EventEnvelope, *, topic: str, partition_key: str | None = None) -> None:
        """Publish an envelope and count it."""
        await self.send(
            topic=topic,
            key=partition_key.encode("utf-8") if partition_key else None,
            value=envelope.to_bytes(),
            headers=[
                ("event_type", envelope.event_type.encode()),
                ("event_version", str(envelope.event_version).encode()),
                ("producer", envelope.producer.encode()),
            ],
        )
        EVENTS_PUBLISHED_TOTAL.labels(self._settings.service_name, envelope.event_type).inc()


@dataclass(frozen=True, slots=True)
class MessageContext:
    """Broker coordinates for one consumed message (used by dedupe and diagnostics)."""

    topic: str
    partition: int
    offset: int
    key: str | None
    headers: dict[str, str]


EventHandler = Callable[[EventEnvelope, MessageContext], Awaitable[None]]


class EventConsumer:
    """Consume one or more topics and dispatch validated envelopes to a handler."""

    def __init__(
        self,
        settings: ServiceSettings,
        *,
        topics: Sequence[str],
        group_id: str,
        handler: EventHandler,
        dlq_producer: KafkaProducer | None = None,
        dlq_enabled: bool = True,
    ) -> None:
        self._settings = settings
        self._topics = list(topics)
        self._group_id = group_id
        self._handler = handler
        self._dlq_producer = dlq_producer
        self._dlq_enabled = dlq_enabled
        self._consumer: AIOKafkaConsumer | None = None
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.running:
            return
        self._consumer = AIOKafkaConsumer(
            *self._topics,
            bootstrap_servers=self._settings.kafka_bootstrap_list,
            group_id=self._group_id,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
            max_poll_records=100,
            value_deserializer=None,
        )
        await self._consumer.start()
        self._stop.clear()
        self._task = asyncio.create_task(self.run(), name=f"consumer-{self._group_id}")
        logger.info(
            "event consumer started",
            extra={"group_id": self._group_id, "topics": ",".join(self._topics)},
        )

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=15)
            except TimeoutError:
                self._task.cancel()
            finally:
                self._task = None
        if self._consumer is not None:
            await self._consumer.stop()
            self._consumer = None
        logger.info("event consumer stopped", extra={"group_id": self._group_id})

    async def run(self) -> None:
        assert self._consumer is not None
        consumer = self._consumer
        messages_since_lag = 0
        while not self._stop.is_set():
            try:
                batches = await consumer.getmany(timeout_ms=self._settings.kafka_consumer_poll_timeout_ms)
            except KafkaError:
                logger.exception("kafka poll failed; retrying")
                await asyncio.sleep(1.0)
                continue

            for messages in batches.values():
                for message in messages:
                    try:
                        await self._process_one(message)
                    except Exception:
                        logger.exception("Stopping consumer with uncommitted batch")
                        return
                    messages_since_lag += 1
                if messages_since_lag >= 50:
                    await self._report_lag(consumer)
                    messages_since_lag = 0

            if batches:
                try:
                    await consumer.commit()
                except KafkaError:  # pragma: no cover - broker may be restarting
                    logger.exception("offset commit failed; messages will be redelivered")

    async def _process_one(self, message: object) -> None:
        topic = getattr(message, "topic", "")
        partition = int(getattr(message, "partition", 0))
        offset = int(getattr(message, "offset", 0))
        raw_headers = getattr(message, "headers", None) or []
        headers = {
            key: value.decode("utf-8", errors="replace") if isinstance(value, (bytes, bytearray)) else str(value)
            for key, value in raw_headers
        }
        raw_value = getattr(message, "value", b"")
        key_bytes = getattr(message, "key", None)
        key = key_bytes.decode("utf-8", errors="replace") if isinstance(key_bytes, (bytes, bytearray)) else None

        event_type = "unknown"
        try:
            envelope = EventEnvelope.from_bytes(raw_value)
            event_type = envelope.event_type
            correlation_id_var.set(envelope.correlation_id or "-")
            context = MessageContext(
                topic=topic, partition=partition, offset=offset, key=key, headers=headers
            )
            await self._dispatch_with_retries(envelope, context)
            EVENTS_CONSUMED_TOTAL.labels(self._settings.service_name, event_type, "success").inc()
        except UnknownEventTypeError as exc:
            EVENTS_CONSUMED_TOTAL.labels(self._settings.service_name, event_type, "unknown_type").inc()
            logger.warning("unregistered event type; routing to DLQ", extra={"error": str(exc)})
            await self._send_to_dlq(topic, raw_value, headers, str(exc))
        except Exception as exc:
            EVENTS_CONSUMED_TOTAL.labels(self._settings.service_name, event_type, "failure").inc()
            logger.exception("event handling failed; routing to DLQ")
            await self._send_to_dlq(topic, raw_value, headers, str(exc))

    async def _dispatch_with_retries(self, envelope: EventEnvelope, context: MessageContext) -> None:
        attempts = self._settings.kafka_max_retries + 1
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                await self._handler(envelope, context)
                return
            except UnknownEventTypeError:
                raise
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_error = exc
                if attempt >= attempts:
                    break
                backoff = (self._settings.kafka_retry_backoff_ms / 1000.0) * (2 ** (attempt - 1))
                logger.warning(
                    "event handler attempt failed; retrying",
                    extra={
                        "event_type": envelope.event_type,
                        "event_id": str(envelope.event_id),
                        "attempt": attempt,
                        "backoff_seconds": backoff,
                        "error": str(exc),
                    },
                )
                await asyncio.sleep(backoff)
        assert last_error is not None
        raise last_error

    async def _send_to_dlq(self, source_topic: str, raw_value: bytes, headers: dict[str, str], error: str) -> None:
        if not self._dlq_enabled:
            return
        if self._dlq_producer is None:
            raise RuntimeError("DLQ producer unavailable, refusing to commit offset")
        target = dlq_topic(source_topic)
        payload = json.dumps(
            {
                "error": error[:2000],
                "source_topic": source_topic,
                "consumer_group": self._group_id,
                "original": raw_value.decode("utf-8", errors="replace")[:100000],
            }
        ).encode("utf-8")
        # Keep this batch uncommitted until the broker acknowledges the dead letter.
        for attempt in range(self._settings.kafka_max_retries + 1):
            try:
                await self._dlq_producer.send(
                    topic=target,
                    key=None,
                    value=payload,
                    headers=[("error", error[:500].encode()), *[(k, v.encode()) for k, v in headers.items()]],
                )
                EVENTS_DLQ_TOTAL.labels(self._settings.service_name, headers.get("event_type", "unknown")).inc()
                logger.error("event routed to DLQ", extra={"dlq_topic": target})
                return
            except Exception:
                if attempt == self._settings.kafka_max_retries:
                    raise
                logger.exception("DLQ publication failed, retrying before offset commit")
                delay = self._settings.kafka_retry_backoff_ms / 1000.0 * 2**attempt
                await asyncio.sleep(min(delay, 30.0))

    async def _report_lag(self, consumer: AIOKafkaConsumer) -> None:
        try:
            assignment = consumer.assignment()
            if not assignment:
                return
            end_offsets = await consumer.end_offsets(list(assignment))
            for topic_partition in assignment:
                position = await consumer.position(topic_partition)
                highwater = end_offsets.get(topic_partition, position)
                KAFKA_CONSUMER_LAG.labels(
                    self._settings.service_name,
                    topic_partition.topic,
                    str(topic_partition.partition),
                ).set(max(0, highwater - position))
        except Exception:  # pragma: no cover - lag reporting is best-effort
            logger.debug("consumer lag reporting failed", exc_info=True)


async def wait_for_broker(settings: ServiceSettings, *, timeout_seconds: float = 30.0) -> bool:
    """Best-effort readiness probe for the event backbone."""
    if not settings.kafka_enabled:
        return False
    admin = AIOKafkaAdminClient(bootstrap_servers=settings.kafka_bootstrap_list, request_timeout_ms=3000)
    try:
        await asyncio.wait_for(admin.start(), timeout=timeout_seconds)
        await admin.list_topics()
        return True
    except Exception:
        logger.warning("event broker not reachable", exc_info=True)
        return False
    finally:
        try:
            await admin.close()
        except Exception:  # pragma: no cover
            logger.debug("admin client close failed", exc_info=True)
