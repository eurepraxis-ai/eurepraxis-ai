"""The bus is a notification, not a record, so the tests that matter are the
ones proving it cannot break the thing that does the recording."""

from __future__ import annotations

import asyncio

import eurepraxis_bus as bus
import pytest


@pytest.fixture(autouse=True)
def _no_bus(monkeypatch):
    monkeypatch.delenv("NATS_URL", raising=False)
    bus._connection = None
    bus._unreachable = False
    yield
    bus._connection = None
    bus._unreachable = False


def test_a_subject_names_the_event_and_the_run():
    assert bus.subject("DocumentParsed", "run-20261008-1823") == (
        "eurepraxis.DocumentParsed.run-20261008-1823"
    )
    assert bus.subject("DocumentParsed") == "eurepraxis.DocumentParsed"


def test_a_separator_in_an_id_cannot_move_the_subject():
    # Left alone, "run.1" would publish one token deeper than any subscriber
    # is listening, and the event would be silently lost.
    assert bus.subject("Parsed", "run.1") == "eurepraxis.Parsed.run_1"
    assert bus.subject("Parsed", "run 1") == "eurepraxis.Parsed.run_1"
    assert bus.subject("Parsed", "") == "eurepraxis.Parsed.unknown"


def test_a_wildcard_survives_only_as_a_whole_token():
    # `wait` subscribes with `*` as the event, so folding it into text would
    # listen on a subject nothing publishes to and never wake.
    assert bus.subject("*", "run-1") == "eurepraxis.*.run-1"
    assert bus.subject("Parsed", "*") == "eurepraxis.Parsed.*"
    assert bus.subject("Parsed", "run*1") == "eurepraxis.Parsed.run_1"


def test_without_a_url_the_bus_is_inert_rather_than_failing():
    assert bus.enabled() is False
    assert asyncio.run(bus.connect()) is None
    assert asyncio.run(bus.publish({"event": "DocumentParsed", "research_id": "run-1"})) is False


def test_an_unreachable_bus_gives_up_instead_of_hanging_the_run(monkeypatch, caplog):
    """The reason this test has a clock in it.

    nats-py retries the *initial* connect, so a misconfigured URL blocked the
    first stage of every run forever rather than degrading to no bus at all.
    """
    monkeypatch.setenv("NATS_URL", "nats://127.0.0.1:1")

    async def run() -> tuple[bool, float]:
        loop = asyncio.get_running_loop()
        started = loop.time()
        sent = await bus.publish({"event": "DocumentParsed", "research_id": "run-1"})
        return sent, loop.time() - started

    published, elapsed = asyncio.run(run())

    assert published is False
    assert elapsed < bus.CONNECT_BUDGET + 2
    assert "event bus unavailable" in caplog.text


def test_an_unreachable_bus_is_only_discovered_once(monkeypatch):
    # Fourteen stages must not each pay the connect budget to learn the same
    # thing, which is what made this worth remembering rather than retrying.
    monkeypatch.setenv("NATS_URL", "nats://127.0.0.1:1")
    attempts = 0

    async def run() -> float:
        nonlocal attempts
        loop = asyncio.get_running_loop()
        await bus.publish({"event": "A", "research_id": "run-1"})
        started = loop.time()
        for _ in range(14):
            await bus.publish({"event": "A", "research_id": "run-1"})
            attempts += 1
        return loop.time() - started

    elapsed = asyncio.run(run())

    assert attempts == 14
    assert elapsed < 0.5


def test_waiting_without_a_bus_sleeps_the_timeout_rather_than_spinning():
    # The stream calls this in a loop. Returning immediately would turn a
    # two-second poll into a busy wait against MongoDB.
    async def run() -> tuple[bool, float]:
        loop = asyncio.get_running_loop()
        started = loop.time()
        woken = await bus.wait("run-1", timeout=0.05)
        return woken, loop.time() - started

    woken, elapsed = asyncio.run(run())
    assert woken is False
    assert elapsed >= 0.05


def test_watching_without_a_bus_yields_nothing_and_does_not_hang():
    async def run() -> list:
        return [event async for event in bus.watch("eurepraxis.>")]

    assert asyncio.run(run()) == []


def test_both_languages_agree_on_the_subject():
    """The Rust publisher and this subscriber must name the same subject.

    They are separate implementations, so nothing but a test keeps them in
    step; a disagreement here means events are published where nobody listens.
    """
    rust = (
        "eurepraxis.DocumentParsed.run-20261008-1823",
        "eurepraxis.Parsed.run_1",
        "eurepraxis.Parsed.unknown",
        "eurepraxis.unknown.unknown",
    )
    assert bus.subject("DocumentParsed", "run-20261008-1823") == rust[0]
    assert bus.subject("Parsed", "run.1") == rust[1]
    assert bus.subject("Parsed", "") == rust[2]
    assert bus.subject("", "") == rust[3]
