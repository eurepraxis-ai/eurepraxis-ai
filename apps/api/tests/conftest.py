"""Keep password hashing cheap in this package's tests."""

import os

import pytest

os.environ.setdefault("EUREPRAXIS_PASSWORD_ROUNDS", "1200")


@pytest.fixture(autouse=True)
def _fresh_throttle(monkeypatch):
    """Give every test its own rate-limit window.

    Attempt counts are process-global, as they must be to limit anything, so a
    suite that creates several accounts exhausts the hourly registration limit
    partway through and the remaining tests see 429 instead of what they
    assert. The counter is rebuilt per test rather than the limits relaxed:
    weakening a defence so a test suite fits through it is how the defence
    stops being one.

    REDIS_URL is unset for the duration. Importing any package that loads .env
    is enough to point the limiter at Redis, where counts survive a reset of
    the in-process counter and carry an hour-long expiry — so the suite passed
    alone and failed whenever something else pulled dotenv in first.
    """
    from eurepraxis_api.services import throttle

    monkeypatch.delenv("REDIS_URL", raising=False)
    # Same reason as REDIS_URL: .env is loaded by anything that imports a
    # package, and a real bus would make the stream tests talk to it.
    monkeypatch.delenv("NATS_URL", raising=False)
    throttle._counter = None
    yield
    throttle._counter = None
