"""Token bucket for model calls.

The decision is pure, so a test can replay it. Redis holds the bucket only
when `REDIS_URL` is set. With that variable unset, extraction proceeds, which
is what the offline tests rely on.
"""

from __future__ import annotations

import logging
import os
import time

log = logging.getLogger("eurepraxis.research")

_KEY = "eurepraxis:extract"
_RATE = 2.0
_CAPACITY = 8.0

_LUA = """
local now = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local capacity = tonumber(ARGV[3])
local data = redis.call('HMGET', KEYS[1], 'tokens', 'updated')
local tokens = tonumber(data[1])
local updated = tonumber(data[2])
if tokens == nil then tokens = capacity end
if updated == nil then updated = now end
local elapsed = now - updated
if elapsed < 0 then elapsed = 0 end
tokens = math.min(capacity, tokens + elapsed * rate)
local allowed = 0
if tokens >= 1 then
  tokens = tokens - 1
  allowed = 1
end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'updated', now)
redis.call('EXPIRE', KEYS[1], 120)
return allowed
"""


def refill(tokens: float, updated: float, now: float, rate: float, capacity: float) -> float:
    """Tokens available at `now` after refilling from `updated`."""
    elapsed = max(0.0, now - updated)
    return min(capacity, tokens + elapsed * rate)


def decide(
    tokens: float, updated: float, now: float, rate: float, capacity: float
) -> tuple[bool, float]:
    """Whether one call may proceed, and the tokens left if it does."""
    filled = refill(tokens, updated, now, rate, capacity)
    if filled < 1:
        return False, filled
    return True, filled - 1


def _redis_allow(url: str, now: float) -> bool:
    import redis

    client = redis.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
    allowed = client.eval(_LUA, 1, _KEY, now, _RATE, _CAPACITY)
    return bool(int(allowed))


def acquire(now: float | None = None) -> bool:
    """Take one token, or allow the call when Redis is not configured.

    A closed bucket waits briefly. A Redis that cannot be reached does not
    stop the investigation; the warning is the record of that.
    """
    url = os.getenv("REDIS_URL")
    if not url:
        return True

    moment = time.time() if now is None else now
    for _ in range(5):
        try:
            if _redis_allow(url, moment):
                return True
        except Exception as exc:  # noqa: BLE001 - a limiter must not hide the extraction
            log.warning("rate limiter unavailable (%.80s); proceeding", exc)
            return True
        time.sleep(0.2)
        moment = time.time()
    log.warning("rate limit still closed; proceeding")
    return True
