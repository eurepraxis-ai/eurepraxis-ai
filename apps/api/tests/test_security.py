"""The transport-level defences. A rate limiter that can be stepped around, or
CORS that admits any origin, fails silently and looks fine."""

from __future__ import annotations

import pytest
from eurepraxis_api.dependencies import client_identity, enforce_throttle
from eurepraxis_api.security import DEFAULT_ORIGINS, HEADERS, origins
from eurepraxis_api.services import throttle
from fastapi import HTTPException
from starlette.datastructures import Headers


class FakeRequest:
    def __init__(self, host: str = "198.51.100.7", forwarded: str | None = None):
        self.client = type("C", (), {"host": host})()
        self.headers = Headers({"x-forwarded-for": forwarded} if forwarded else {})


@pytest.fixture(autouse=True)
def fresh_counter(monkeypatch):
    monkeypatch.delenv("EUREPRAXIS_TRUSTED_PROXY", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    throttle._counter = None
    yield
    throttle._counter = None


def test_attempts_are_allowed_up_to_the_limit_then_refused():
    attempts, _ = throttle.limit_for("login")

    for count in range(1, attempts + 1):
        assert throttle.decide(count, "login", 60).allowed, count

    refused = throttle.decide(attempts + 1, "login", 60)
    assert not refused.allowed
    assert refused.retry_after >= 1


def test_password_reset_is_tighter_than_sign_in():
    # Each attempt sends mail to an address the caller does not control, so an
    # unthrottled endpoint is a way to harass someone.
    assert throttle.limit_for("forgot")[0] < throttle.limit_for("login")[0]


def test_remaining_is_reported_so_a_client_can_back_off():
    attempts, _ = throttle.limit_for("login")
    decision = throttle.decide(1, "login", 60)

    assert decision.remaining == attempts - 1
    assert decision.headers["X-RateLimit-Remaining"] == str(attempts - 1)
    assert "Retry-After" not in decision.headers


def test_a_refusal_tells_the_client_when_to_return():
    decision = throttle.decide(999, "login", 42)

    assert decision.headers["Retry-After"] == "42"


def test_counting_rolls_over_into_a_new_window():
    counter = throttle.Counter()
    attempts, window = throttle.limit_for("login")

    for _ in range(attempts):
        counter.hit("login", "ip:1.2.3.4", now=1000.0)
    assert not counter.hit("login", "ip:1.2.3.4", now=1000.0).allowed

    # A later window starts the count again rather than refusing forever.
    assert counter.hit("login", "ip:1.2.3.4", now=1000.0 + window * 2).allowed


def test_one_callers_attempts_do_not_limit_another():
    counter = throttle.Counter()
    attempts, _ = throttle.limit_for("login")

    for _ in range(attempts + 1):
        counter.hit("login", "ip:1.1.1.1", now=500.0)

    assert counter.hit("login", "ip:2.2.2.2", now=500.0).allowed


def test_a_forwarded_header_is_ignored_unless_the_proxy_is_trusted():
    # A client sets this header freely. Trusting it unconditionally would let an
    # attacker change identity per request and never meet a limit.
    spoofed = FakeRequest(host="198.51.100.7", forwarded="203.0.113.9")

    assert client_identity(spoofed) == "198.51.100.7"


def test_a_forwarded_header_is_used_when_the_proxy_is_trusted(monkeypatch):
    monkeypatch.setenv("EUREPRAXIS_TRUSTED_PROXY", "1")
    behind_proxy = FakeRequest(host="10.0.0.1", forwarded="203.0.113.9, 10.0.0.1")

    assert client_identity(behind_proxy) == "203.0.113.9"


def test_the_account_is_limited_as_well_as_the_caller():
    """Counting only the caller lets one attacker work through a list of
    addresses; counting only the account lets a botnet spread the attempts."""
    attempts, _ = throttle.limit_for("login")
    email = "someone@example.org"

    for index in range(attempts):
        enforce_throttle(FakeRequest(host=f"10.0.0.{index}"), "login", email)

    with pytest.raises(HTTPException) as refused:
        enforce_throttle(FakeRequest(host="10.0.0.254"), "login", email)

    assert refused.value.status_code == 429
    assert "Retry-After" in refused.value.headers


def test_origins_are_listed_never_wildcarded(monkeypatch):
    # The API issues bearer tokens. A wildcard with credentials would let any
    # site a signed-in user visits spend their token pool.
    monkeypatch.delenv("EUREPRAXIS_CORS_ORIGINS", raising=False)
    assert origins() == list(DEFAULT_ORIGINS)
    assert "*" not in origins()

    monkeypatch.setenv("EUREPRAXIS_CORS_ORIGINS", "https://a.example/, https://b.example")
    assert origins() == ["https://a.example", "https://b.example"]


def test_responses_carry_the_browser_defences():
    assert HEADERS["X-Content-Type-Options"] == "nosniff"
    assert HEADERS["X-Frame-Options"] == "DENY"
    # A reset link in a URL must not travel to a third party in a referer.
    assert HEADERS["Referrer-Policy"] == "no-referrer"
    # HSTS is absent on purpose: meaningful only over HTTPS, and sent from a
    # local HTTP API it would pin a developer's browser to a missing scheme.
    assert not any(h.lower().startswith("strict-transport") for h in HEADERS)
