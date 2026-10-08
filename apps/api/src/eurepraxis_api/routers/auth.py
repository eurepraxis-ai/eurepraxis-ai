"""Account routes the web companion calls.

The raw access token is returned once. Later requests present it as
`Authorization: Bearer`. Forgot-password always answers the same way unless
EUREPRAXIS_EXPOSE_RESET_TOKEN=1, which adds the reset token for local use.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header

from eurepraxis_api.dependencies import get_db, raise_account
from eurepraxis_api.schemas.auth import (
    AccountOut,
    ForgotIn,
    ForgotOut,
    ResetIn,
    SessionOut,
    SignInIn,
    SignUpIn,
)
from eurepraxis_api.services import accounts

router = APIRouter(prefix="/auth", tags=["auth"])


def _session(result: dict[str, Any]) -> SessionOut:
    return SessionOut(
        access_token=result["access_token"],
        expires_at=result["expires_at"],
        account=AccountOut(**accounts.public_account(result["account"])),
    )


@router.post("/accounts", status_code=201)
def create_account(body: SignUpIn) -> SessionOut:
    try:
        return _session(accounts.register(get_db(), body.name, body.email, body.password))
    except accounts.AccountError as exc:
        raise_account(exc)


@router.post("/login")
def login(body: SignInIn) -> SessionOut:
    try:
        return _session(accounts.authenticate(get_db(), body.email, body.password))
    except accounts.AccountError as exc:
        raise_account(exc)


@router.post("/logout", status_code=204)
def logout(authorization: Annotated[str | None, Header()] = None) -> None:
    accounts.revoke(get_db(), authorization)


@router.get("/account")
def current_account(authorization: Annotated[str | None, Header()] = None) -> AccountOut:
    try:
        account = accounts.authorize(get_db(), authorization)
    except accounts.AccountError as exc:
        raise_account(exc)
    return AccountOut(**accounts.public_account(account))


@router.post("/forgot-password", response_model_exclude_none=True)
def forgot_password(body: ForgotIn) -> ForgotOut:
    try:
        token = accounts.prepare_reset(
            get_db(),
            body.email,
            expose=accounts.expose_reset_tokens(),
        )
    except accounts.AccountError as exc:
        raise_account(exc)
    message = "If a workspace uses that email, a reset was prepared."
    return ForgotOut(status="accepted", message=message, reset_token=token)


@router.post("/reset-password")
def reset_password(body: ResetIn) -> SessionOut:
    try:
        return _session(accounts.reset_password(get_db(), body.token, body.password))
    except accounts.AccountError as exc:
        raise_account(exc)
