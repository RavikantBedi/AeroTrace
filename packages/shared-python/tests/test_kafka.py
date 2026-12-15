"""A failed dead-letter write must not allow a batch to commit."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aerotrace_shared.config import ServiceSettings
from aerotrace_shared.kafka import EventConsumer, KafkaProducer


async def test_dlq_retries_same_message_before_returning() -> None:
    producer = AsyncMock(spec=KafkaProducer)
    producer.send.side_effect = [OSError("offline"), None]
    consumer = EventConsumer(
        ServiceSettings(kafka_max_retries=1), topics=["aerotrace.inventory.events.v1"], group_id="test",
        handler=AsyncMock(), dlq_producer=producer,
    )
    with patch("aerotrace_shared.kafka.asyncio.sleep", new_callable=AsyncMock) as delay:
        await consumer._send_to_dlq("aerotrace.inventory.events.v1", b"invalid", {}, "invalid")
    delay.assert_awaited_once()
    assert producer.send.await_count == 2
    first, second = producer.send.await_args_list
    assert first == second
    assert first.kwargs["topic"] == "aerotrace.inventory.events.v1.dlq"


async def test_dlq_failure_stops_before_committing_batch() -> None:
    producer = AsyncMock(spec=KafkaProducer)
    producer.send.side_effect = OSError("offline")
    consumer = EventConsumer(
        ServiceSettings(kafka_max_retries=1, kafka_retry_backoff_ms=0),
        topics=["aerotrace.inventory.events.v1"], group_id="test",
        handler=AsyncMock(), dlq_producer=producer,
    )
    message = SimpleNamespace(
        topic="aerotrace.inventory.events.v1", partition=0, offset=1, value=b"invalid", headers=[]
    )
    broker = AsyncMock()
    broker.getmany.side_effect = [{"partition": [message]}]
    consumer._consumer = broker
    await consumer.run()
    assert producer.send.await_count == 2
    broker.commit.assert_not_awaited()
