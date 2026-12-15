"""Retry and backoff utilities shared by AeroTrace services.

Exponential backoff with jitter, a retry decorator, and idempotency-key generation.
Safe for async consumers; no import-time side effects.
"""

from __future__ import annotations

import asyncio
import secrets
import uuid
from collections.abc import Awaitable, Callable

DEFAULT_MAX_RETRIES = 5
DEFAULT_BACKOFF_BASE = 0.5
MAX_BACKOFF_SECONDS = 30.0

# SystemRandom is not a predictable PRNG, which keeps this safe under S311/B311.
_rng = secrets.SystemRandom()


def _jitter(backoff: float) -> float:
    """Return a value in ``[0.5 * backoff, 1.5 * backoff)`` to avoid thundering herds."""
    return backoff * _rng.uniform(0.5, 1.5)


async def retry_with_backoff[T](
    coro: Callable[[], Awaitable[T]],
    *,
    max_retries: int = DEFAULT_MAX_RETRIES,
    backoff_base: float = DEFAULT_BACKOFF_BASE,
    max_backoff: float = MAX_BACKOFF_SECONDS,
    retry_exceptions: tuple[type[BaseException], ...] = (Exception,),
) -> T:
    """Execute ``coro`` with exponential backoff and jitter.

    ``max_retries`` counts total attempts (the first call is attempt 1). Retries are
    bounded by design: there is never an infinite retry loop.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            return await coro()
        except retry_exceptions:
            if attempt >= max_retries:
                raise
            backoff = min(backoff_base * (2 ** (attempt - 1)), max_backoff)
            await asyncio.sleep(_jitter(backoff))


def retry[T](
    *,
    max_retries: int = DEFAULT_MAX_RETRIES,
    backoff_base: float = DEFAULT_BACKOFF_BASE,
    max_backoff: float = MAX_BACKOFF_SECONDS,
    retry_exceptions: tuple[type[BaseException], ...] = (Exception,),
) -> Callable[[Callable[..., Awaitable[T]]], Callable[..., Awaitable[T]]]:
    """Decorator form of :func:`retry_with_backoff` for async functions."""

    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        async def wrapper(*args: object, **kwargs: object) -> T:
            return await retry_with_backoff(
                lambda: func(*args, **kwargs),
                max_retries=max_retries,
                backoff_base=backoff_base,
                max_backoff=max_backoff,
                retry_exceptions=retry_exceptions,
            )

        return wrapper

    return decorator


def generate_idempotency_key() -> str:
    """Return a UUID v4 string suitable as a deduplication key."""
    return str(uuid.uuid4())
