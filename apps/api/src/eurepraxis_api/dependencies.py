"""Shared dependencies for the routers."""

from __future__ import annotations

import os
from typing import NoReturn

from fastapi import HTTPException
from starlette.requests import Request

from eurepraxis_api.services import accounts, throttle


def get_db():
    """The account store. A down database becomes 503."""
    try:
        return accounts.store()
    except Exception as exc:  # noqa: BLE001 - the API should say the store is down
        raise HTTPException(status_code=503, detail=f"mongodb unavailable: {exc}") from exc


def raise_account(exc: accounts.AccountError) -> NoReturn:
    raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


def client_identity(request: Request) -> str:
    """Who is calling, for rate-limiting purposes.

    `X-Forwarded-For` is honoured only when `EUREPRAXIS_TRUSTED_PROXY=1`. A
    client can set that header freely, so trusting it unconditionally would let
    an attacker change identity per request and never meet a limit at all —
    turning the limiter into decoration.
    """
    if os.getenv("EUREPRAXIS_TRUSTED_PROXY", "") == "1":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()

    return request.client.host if request.client else "unknown"


def enforce_throttle(request: Request, endpoint: str, email: str | None = None) -> None:
    """Refuse an attempt that exceeds the limit for this endpoint.

    Both the caller and the account are counted. Counting only the caller lets
    one attacker work through a list of addresses; counting only the account
    lets a botnet spread the attempts. Whichever limit is reached first stops
    the request.
    """
    counter = throttle.counter()
    identities = [f"ip:{client_identity(request)}"]
    if email:
        identities.append(f"email:{accounts.normalize_email(email)}")

    for identity in identities:
        decision = counter.hit(endpoint, identity)
        if not decision.allowed:
            raise HTTPException(
                status_code=429,
                detail="Too many attempts. Try again shortly.",
                headers=decision.headers,
            )
