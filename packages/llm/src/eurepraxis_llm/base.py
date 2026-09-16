"""Shared provider behaviour: failure types and retries.

Vendors fail in the same handful of ways — rate limits, transient overload,
truncated output — and the pipeline needs them to mean the same thing whichever
vendor is selected.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable


class LLMError(RuntimeError):
    """A model call failed in a way the caller must handle."""


class TruncatedResponseError(LLMError):
    """The model stopped before producing usable output.

    This exists because the alternative is silence. A thinking model given too
    small a token budget spends it all on reasoning and returns an empty string,
    which downstream reads as "no claims in this passage" — a wrong answer that
    looks exactly like a right one.
    """


#: Status codes worth retrying: rate limit, and transient server-side overload.
RETRYABLE = (429, 500, 502, 503, 504)


def status_of(error: Exception) -> int | None:
    """The HTTP status behind a vendor SDK exception, if there is one."""
    for attribute in ("status_code", "code", "http_status"):
        value = getattr(error, attribute, None)
        if isinstance(value, int):
            return value

    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None)
    return status if isinstance(status, int) else None


async def with_retries[T](
    call: Callable[[], Awaitable[T]],
    *,
    attempts: int = 4,
    base_delay: float = 1.0,
) -> T:
    """Retry a call through rate limits and transient overload.

    Both are routine rather than exceptional: a long ingestion run will meet
    them, and failing the whole batch on one 503 would throw away work that
    succeeded.
    """
    last: Exception | None = None

    for attempt in range(attempts):
        try:
            return await call()
        except Exception as e:  # noqa: BLE001 - re-raised below if not retryable
            if status_of(e) not in RETRYABLE or attempt == attempts - 1:
                raise
            last = e
            # Exponential backoff, jittered so concurrent workers do not retry
            # in lockstep and recreate the spike they are backing off from.
            delay = base_delay * (2**attempt) * (0.5 + random.random())
            await asyncio.sleep(delay)

    raise LLMError(f"exhausted retries: {last}")
