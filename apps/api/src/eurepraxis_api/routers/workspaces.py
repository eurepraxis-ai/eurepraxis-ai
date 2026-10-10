"""Workspace membership routes.

A session says who is calling; a workspace says which pool they are spending and
which runs they may read. Every route here checks both.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header

from eurepraxis_api.dependencies import get_db, raise_account
from eurepraxis_api.services import accounts, workspaces

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _caller(authorization: str | None) -> tuple[Any, Any]:
    db = get_db()
    try:
        return db, accounts.authorize(db, authorization)
    except accounts.AccountError as exc:
        raise_account(exc)


@router.get("")
def mine(authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    db, account = _caller(authorization)
    workspaces.ensure_indexes(db)
    return {"workspaces": workspaces.for_account(db, account)}


@router.post("", status_code=201)
def open_workspace(
    body: dict[str, Any],
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    db, account = _caller(authorization)
    workspaces.ensure_indexes(db)
    # A new shared workspace starts on the free tier: a pool is bought for a
    # workspace, and nothing has been bought for this one yet.
    created = workspaces.create(db, account, str(body.get("name") or ""), plan="Bench")
    return workspaces.public(created, workspaces.OWNER)


@router.get("/{workspace_id}/members")
def members(
    workspace_id: str,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    db, account = _caller(authorization)
    try:
        workspace = workspaces.resolve(db, account, workspace_id)
    except accounts.AccountError as exc:
        raise_account(exc)
    return {"members": workspaces.members(db, workspace)}


@router.post("/{workspace_id}/invites", status_code=201)
def invite(
    workspace_id: str,
    body: dict[str, Any],
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    db, account = _caller(authorization)
    try:
        workspace = workspaces.resolve(db, account, workspace_id)
        token = workspaces.invite(db, workspace, account, str(body.get("email") or ""))
    except accounts.AccountError as exc:
        raise_account(exc)

    # Returned once, like every other token here. Mail delivery is not wired,
    # so the owner passes it on themselves rather than the API pretending to.
    return {"invite_token": token, "expires_in_days": workspaces.INVITE_TTL.days}


@router.delete("/{workspace_id}/members/{account_id}", status_code=204)
def remove_member(
    workspace_id: str,
    account_id: str,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    db, account = _caller(authorization)
    try:
        workspace = workspaces.resolve(db, account, workspace_id)
        workspaces.remove(db, workspace, account, account_id)
    except accounts.AccountError as exc:
        raise_account(exc)


@router.post("/invites/accept")
def accept(
    body: dict[str, Any],
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    db, account = _caller(authorization)
    try:
        workspace = workspaces.accept(db, account, str(body.get("token") or ""))
    except accounts.AccountError as exc:
        raise_account(exc)
    return workspaces.public(workspace, workspaces.MEMBER)
