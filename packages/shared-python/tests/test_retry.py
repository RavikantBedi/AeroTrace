"""Retry/backoff tests."""

from __future__ import annotations

import pytest

from aerotrace_shared.retry import generate_idempotency_key, retry_with_backoff


@pytest.mark.asyncio
async def test_succeeds_after_transient_failures() -> None:
    calls = {"n": 0}

    async def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return "ok"

    result = await retry_with_backoff(flaky, max_retries=5, backoff_base=0.001)
    assert result == "ok"
    assert calls["n"] == 3


@pytest.mark.asyncio
async def test_gives_up_after_max_retries() -> None:
    calls = {"n": 0}

    async def always_fails() -> None:
        calls["n"] += 1
        raise RuntimeError("permanent")

    with pytest.raises(RuntimeError):
        await retry_with_backoff(always_fails, max_retries=3, backoff_base=0.001)
    assert calls["n"] == 3


def test_idempotency_key_is_uuid() -> None:
    key = generate_idempotency_key()
    assert len(key) == 36
    assert key != generate_idempotency_key()
