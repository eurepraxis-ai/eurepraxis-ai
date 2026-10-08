"""Shared dependencies for the routers."""

from __future__ import annotations

from typing import NoReturn

from fastapi import HTTPException

from eurepraxis_api.services import accounts


def get_db():
    """The account store. A down database becomes 503."""
    try:
        return accounts.store()
    except Exception as exc:  # noqa: BLE001 - the API should say the store is down
        raise HTTPException(status_code=503, detail=f"mongodb unavailable: {exc}") from exc


def raise_account(exc: accounts.AccountError) -> NoReturn:
    raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
