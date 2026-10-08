"""The bucket decision does not need Redis."""

from eurepraxis_research.limiter import decide, refill


def test_a_full_bucket_allows_one_call():
    allowed, left = decide(tokens=2, updated=0, now=0, rate=1, capacity=4)
    assert allowed is True
    assert left == 1


def test_an_empty_bucket_refills_with_time():
    assert refill(tokens=0, updated=0, now=3, rate=1, capacity=4) == 3
    allowed, _left = decide(tokens=0, updated=0, now=0, rate=1, capacity=4)
    assert allowed is False


def test_refill_does_not_exceed_capacity():
    assert refill(tokens=3, updated=0, now=100, rate=1, capacity=4) == 4
