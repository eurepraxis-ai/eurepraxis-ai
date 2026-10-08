"""Rate limiting for the endpoints an attacker gets unlimited tries at.

Sign-in, password reset and account creation are the three places where a
stranger may call repeatedly without an account. Everything else behind
`Authorization` is already bounded by the token pool.

Counting is a fixed window rather than a token bucket, because the question
here is "how many attempts in the last minute", not "what sustained rate is
allowed". The decision is a pure function of counts and limits, so it can be
tested without Redis, a clock, or an HTTP request.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

#: Attempts allowed per window, per key.
#:
#: Sign-in is the tightest: a person mistypes a password two or three times,
#: never thirty. Password reset is tighter still, because each attempt sends
#: mail to an address the caller does not control.
LIMITS: dict[str, tuple[int, int]] = {
    # endpoint: (attempts, window seconds)
    "login": (10, 300),
    "forgot": (5, 3600),
    "register": (5, 3600),
    # Briefing and stage questions call a model and do not spend the hosted token pool.
    "brief": (20, 600),
    "ask": (30, 600),
    "suggest": (12, 600),
    "control": (30, 600),
}

DEFAULT_LIMIT = (60, 60)


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    remaining: int
    retry_after: int

    @property
    def headers(self) -> dict[str, str]:
        """What the response tells a well-behaved client."""
        values = {"X-RateLimit-Remaining": str(max(0, self.remaining))}
        if not self.allowed:
            values["Retry-After"] = str(self.retry_after)
        return values


def limit_for(endpoint: str) -> tuple[int, int]:
    return LIMITS.get(endpoint, DEFAULT_LIMIT)


def decide(count: int, endpoint: str, window_remaining: int) -> Decision:
    """Whether an attempt is allowed, given how many preceded it.

    `count` includes the attempt being decided, so the first call arrives as 1.
    """
    attempts, _ = limit_for(endpoint)

    if count > attempts:
        return Decision(False, 0, max(1, window_remaining))
    return Decision(True, attempts - count, 0)


def window_start(now: float, window: int) -> int:
    """The fixed window a moment falls in."""
    return int(now // window) * window


def key_for(endpoint: str, identity: str, now: float) -> str:
    _, window = limit_for(endpoint)
    return f"eurepraxis:throttle:{endpoint}:{identity}:{window_start(now, window)}"


class Counter:
    """Attempt counts, in Redis when configured and in memory otherwise.

    The in-memory fallback is per-process, so it is a development convenience
    rather than a defence: a deployment running more than one worker must set
    REDIS_URL for the limit to mean anything. That is stated plainly rather
    than left for someone to discover.
    """

    def __init__(self) -> None:
        self._memory: dict[str, int] = {}
        self._client = self._connect()

    @staticmethod
    def _connect():
        url = os.getenv("REDIS_URL")
        if not url:
            return None
        try:
            import redis

            client = redis.Redis.from_url(url)
            client.ping()
            return client
        except Exception:
            # A rate limiter that refuses traffic because its store is down
            # turns a cache outage into an outage.
            return None

    @property
    def distributed(self) -> bool:
        return self._client is not None

    def hit(self, endpoint: str, identity: str, now: float | None = None) -> Decision:
        moment = time.time() if now is None else now
        _, window = limit_for(endpoint)
        key = key_for(endpoint, identity, moment)
        expires = window_start(moment, window) + window
        remaining_window = max(1, int(expires - moment))

        if self._client is not None:
            try:
                pipe = self._client.pipeline()
                pipe.incr(key)
                pipe.expire(key, window)
                count = int(pipe.execute()[0])
            except Exception:
                count = self._hit_memory(key)
        else:
            count = self._hit_memory(key)

        return decide(count, endpoint, remaining_window)

    def _hit_memory(self, key: str) -> int:
        # Old windows are dropped wholesale: keys carry their window, so
        # anything with a different suffix is finished.
        prefix = key.rsplit(":", 1)[0]
        for existing in [k for k in self._memory if k.startswith(prefix) and k != key]:
            del self._memory[existing]

        self._memory[key] = self._memory.get(key, 0) + 1
        return self._memory[key]

    def reset(self) -> None:
        self._memory.clear()


_counter: Counter | None = None


def counter() -> Counter:
    global _counter
    if _counter is None:
        _counter = Counter()
    return _counter
