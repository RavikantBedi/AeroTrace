"""Redis-backed fixed-window rate limiting (per caller identity).

Development note: if Redis is unavailable the limiter fails OPEN and logs a warning, so a
cache outage degrades throughput rather than taking the platform down. This is recorded
in STATUS.md as a known limitation.
"""

from __future__ import annotations

import time

import redis.asyncio as aioredis

from aerotrace_shared.errors import RateLimitedError, ServiceUnavailableError
from aerotrace_shared.logging import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """One counter per identity per 60-second window."""

    def __init__(self, client: aioredis.Redis, *, per_minute: int, fail_closed: bool = False) -> None:
        self._fail_closed = fail_closed
        self._client = client
        self._per_minute = per_minute

    async def check(self, identity: str) -> None:
        window = int(time.time() // 60)
        key = f"aerotrace:ratelimit:{identity}:{window}"
        try:
            count = await self._client.incr(key)
            if count == 1:
                await self._client.expire(key, 60)
        except Exception as exc:
            if self._fail_closed:
                raise ServiceUnavailableError("Rate limit service unavailable") from exc
            logger.warning("rate limiter unavailable; allowing request", exc_info=True)
            return
        if count > self._per_minute:
            retry_after = 60 - int(time.time() % 60)
            raise RateLimitedError(
                "Rate limit exceeded", retry_after_seconds=max(1, retry_after)
            )
