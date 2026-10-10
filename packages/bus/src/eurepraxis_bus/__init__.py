"""The domain event bus.

The `events` collection in MongoDB is the durable record of what a run did, and
it stays that way: it is what a reconnecting browser reads, what a resumed run
reads, and what is still true after everything here has been restarted. This
module is the other half — the notification that something just happened, so a
reader does not have to poll to find out.

That division decides the two things worth deciding here:

Publishing is best-effort. A failed publish is logged and swallowed, because
the event is already recorded in MongoDB by the time we get here; failing a
research run because a notification bus was unreachable would trade a durable
success for a transient outage. The subject names are therefore a convenience
for subscribers, not a delivery guarantee, and core NATS rather than JetStream
is the honest choice: a subscriber that was down catches up from MongoDB, which
it can do correctly, instead of from a replay buffer, which it cannot.

Without NATS_URL every function here is inert, and the pipeline runs exactly as
it did before the bus existed. That is not a fallback, it is the common case:
the single-machine deployment has nothing to fan out to.

Subjects are `eurepraxis.<EventName>.<research_id>`, so a worker can watch one
kind of event across every run (`eurepraxis.DocumentParsed.*`) or everything
about one run (`eurepraxis.*.run-20261008-1823`).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Any

from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger(__name__)

ROOT = "eurepraxis"

# `.` separates subject tokens, and `*` and `>` are wildcards, so an id
# carrying one would silently publish somewhere else.
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]")

# How long a publisher may spend trying to reach the bus before giving up. A
# research run is not allowed to wait longer than this for a notification.
CONNECT_BUDGET = 3.0

_connection: Any = None
_lock: asyncio.Lock | None = None
_unreachable = False


def url() -> str | None:
    return os.getenv("NATS_URL") or None


def enabled() -> bool:
    return url() is not None


def token(value: str) -> str:
    """One subject token, with anything structural removed.

    A token that is exactly `*` or `>` is left alone: those are the wildcards a
    subscriber needs, and folding them into text would quietly subscribe to a
    subject nothing publishes on.
    """
    text = str(value or "")
    if text in {"*", ">"}:
        return text
    cleaned = _UNSAFE.sub("_", text).strip("_")
    return cleaned or "unknown"


def subject(event: str, research_id: str | None = None) -> str:
    """Where an event is published."""
    parts = [ROOT, token(event)]
    if research_id is not None:
        parts.append(token(research_id))
    return ".".join(parts)


async def connect() -> Any:
    """The shared connection, or None when there is no bus configured.

    One connection per process, created on first use. The lock matters because
    several stages can publish at once and two connections would be opened for
    the same process.
    """
    global _connection, _lock, _unreachable
    target = url()
    if target is None or _unreachable:
        return None

    if _connection is not None and not _connection.is_closed:
        return _connection

    if _lock is None:
        _lock = asyncio.Lock()

    async with _lock:
        if _connection is not None and not _connection.is_closed:
            return _connection
        if _unreachable:
            return None
        try:
            import nats

            _connection = await asyncio.wait_for(
                nats.connect(
                    target,
                    name="eurepraxis",
                    connect_timeout=2,
                    # Bounded, and bounded again by the budget below. A
                    # publisher must not block a research run waiting for a
                    # bus, and `-1` here retries the *initial* connect
                    # forever: a misconfigured URL would hang the first stage
                    # of every run rather than degrading to no bus at all.
                    max_reconnect_attempts=2,
                ),
                timeout=CONNECT_BUDGET,
            )
        except Exception as exc:  # noqa: BLE001 - an unreachable bus is not an error here
            log.warning("event bus unavailable at %s: %s", target, exc)
            _connection = None
            # Remembered, so a run with fourteen stages does not spend the
            # budget fourteen times discovering the same thing. The cost is
            # that a bus which comes up later is not picked up until this
            # process restarts, which is affordable precisely because MongoDB
            # is the record and this is only the notification.
            _unreachable = True
    return _connection


async def close() -> None:
    global _connection, _unreachable
    _unreachable = False
    if _connection is not None:
        with suppress(Exception):
            await _connection.drain()
        _connection = None


async def publish(event: dict[str, Any]) -> bool:
    """Announce one event. Returns whether it actually went out.

    The caller is not expected to check: the event is already in MongoDB, and
    this is the notification, not the record.
    """
    name = str(event.get("event") or "StageCompleted")
    research_id = event.get("research_id")

    connection = await connect()
    if connection is None:
        return False

    try:
        payload = json.dumps(event, separators=(",", ":"), default=str).encode()
        await connection.publish(subject(name, research_id), payload)
        return True
    except Exception as exc:  # noqa: BLE001 - see the module docstring
        log.warning("could not publish %s: %s", name, exc)
        return False


async def watch(pattern: str, queue: str | None = None) -> AsyncIterator[dict[str, Any]]:
    """Every event matching a subject pattern, as it arrives.

    A queue group name makes several copies of a worker share the events
    between them rather than each handling all of them.
    """
    connection = await connect()
    if connection is None:
        return

    subscription = await connection.subscribe(pattern, queue=queue or "")
    try:
        async for message in subscription.messages:
            try:
                yield json.loads(message.data)
            except (ValueError, TypeError):
                log.warning("ignoring malformed event on %s", message.subject)
    finally:
        with suppress(Exception):
            await subscription.unsubscribe()


async def wait(research_id: str, timeout: float) -> bool:
    """Block until something happens to this run, or the timeout passes.

    Returns True if an event arrived. A reader without a bus gets the timeout
    slept through and polls as it always did, which is why the caller can use
    this unconditionally.
    """
    connection = await connect()
    if connection is None:
        await asyncio.sleep(timeout)
        return False

    try:
        subscription = await connection.subscribe(subject("*", research_id))
    except Exception as exc:  # noqa: BLE001
        log.warning("could not watch %s: %s", research_id, exc)
        await asyncio.sleep(timeout)
        return False

    try:
        await subscription.next_msg(timeout=timeout)
        return True
    except Exception:  # noqa: BLE001 - a timeout is the ordinary outcome
        return False
    finally:
        with suppress(Exception):
            await subscription.unsubscribe()
