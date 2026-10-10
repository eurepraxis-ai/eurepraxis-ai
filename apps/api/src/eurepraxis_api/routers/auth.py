"""Account routes the web companion calls.

The raw access token is returned once. Later requests present it as
`Authorization: Bearer`. Forgot-password always answers the same way unless
EUREPRAXIS_EXPOSE_RESET_TOKEN=1, which adds the reset token for local use.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header
from starlette.requests import Request

from eurepraxis_api.dependencies import enforce_throttle, get_db, raise_account
from eurepraxis_api.schemas.auth import (
    AccountOut,
    ForgotIn,
    ForgotOut,
    ResetIn,
    SessionOut,
    SignInIn,
    SignUpIn,
)
from eurepraxis_api.services import accounts, workspaces

router = APIRouter(prefix="/auth", tags=["auth"])


def _session(result: dict[str, Any]) -> SessionOut:
    account = result["account"]
    return SessionOut(
        access_token=result["access_token"],
        expires_at=result["expires_at"],
        account=AccountOut(**accounts.public_account(account, _pool(account))),
    )


def _pool(account: dict[str, Any]) -> dict[str, Any]:
    """The personal workspace, which is where the plan and the pool live."""
    return workspaces.personal_for(get_db(), account)


@router.post("/accounts", status_code=201)
def create_account(request: Request, body: SignUpIn) -> SessionOut:
    enforce_throttle(request, "register", body.email)
    try:
        return _session(accounts.register(get_db(), body.name, body.email, body.password))
    except accounts.AccountError as exc:
        raise_account(exc)


@router.post("/login")
def login(request: Request, body: SignInIn) -> SessionOut:
    enforce_throttle(request, "login", body.email)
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
    return AccountOut(**accounts.public_account(account, _pool(account)))


@router.post("/forgot-password", response_model_exclude_none=True)
def forgot_password(request: Request, body: ForgotIn) -> ForgotOut:
    # Tighter than sign-in: each attempt sends mail to an address the caller
    # does not control, so an unthrottled endpoint is a way to harass someone.
    enforce_throttle(request, "forgot", body.email)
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
def reset_password(request: Request, body: ResetIn) -> SessionOut:
    # Guessing a reset token is guessing 256 bits, but the attempt is free
    # without this.
    enforce_throttle(request, "login")
    try:
        return _session(accounts.reset_password(get_db(), body.token, body.password))
    except accounts.AccountError as exc:
        raise_account(exc)
