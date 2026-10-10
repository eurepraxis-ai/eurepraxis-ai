"""Checkout and webhook routes.

The checkout route is authenticated and only ever returns a URL. The webhook
route is unauthenticated by necessity — Dodo calls it — and is therefore the
one place where a signature is the only thing standing between a stranger and
a twenty-million-token pool.
"""

from __future__ import annotations

import os
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request

from eurepraxis_api.dependencies import get_db, raise_account
from eurepraxis_api.services import accounts, billing, workspaces
from eurepraxis_api.services.accounts import PLANS

router = APIRouter(prefix="/billing", tags=["billing"])


@router.get("/plans")
def plans() -> dict[str, Any]:
    """What can be bought here, and whether it can be bought at all."""
    return {
        "configured": billing.configured(),
        "environment": billing.ENVIRONMENT,
        "plans": [
            {
                "name": name,
                "tokens": pool,
                "purchasable": name != billing.FREE_PLAN and billing.configured(),
            }
            for name, pool in PLANS.items()
        ],
    }


@router.post("/checkout")
def checkout(
    request: Request,
    body: dict[str, Any],
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    db = get_db()
    try:
        account = accounts.authorize(db, authorization)
    except accounts.AccountError as exc:
        raise_account(exc)

    plan = str(body.get("plan") or "")
    return_url = str(body.get("return_url") or os.getenv("EUREPRAXIS_RETURN_URL") or "") or str(
        request.base_url
    )

    # Checked here as well as in the webhook: an id the caller does not own
    # must not reach Dodo's metadata at all.
    workspace_id = str(body.get("workspace_id") or "") or None
    if workspace_id:
        try:
            workspace = workspaces.resolve(db, account, workspace_id)
            workspaces.require_owner(db, workspace, account)
        except accounts.AccountError as exc:
            raise_account(exc)

    try:
        return {"checkout_url": billing.start_checkout(account, plan, return_url, workspace_id)}
    except billing.BillingError as exc:
        raise_account(accounts.AccountError(exc.status, exc.detail))


@router.post("/portal")
def portal(
    request: Request,
    body: dict[str, Any],
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    """Open the customer portal for a workspace's subscription.

    Owner only, and by the same reasoning as checkout: the portal can cancel a
    subscription and change a card, so a member who merely spends the pool must
    not reach it.
    """
    db = get_db()
    try:
        account = accounts.authorize(db, authorization)
    except accounts.AccountError as exc:
        raise_account(exc)

    try:
        workspace = workspaces.resolve(db, account, str(body.get("workspace_id") or "") or None)
        workspaces.require_owner(db, workspace, account)
    except accounts.AccountError as exc:
        raise_account(exc)

    return_url = str(body.get("return_url") or os.getenv("EUREPRAXIS_RETURN_URL") or "") or str(
        request.base_url
    )
    try:
        return {"portal_url": billing.portal_link(workspace, return_url)}
    except billing.BillingError as exc:
        raise_account(accounts.AccountError(exc.status, exc.detail))


@router.post("/webhook")
async def webhook(request: Request) -> dict[str, str]:
    """Receive a subscription event from Dodo.

    The pool is granted here and nowhere else. A customer returning from
    checkout proves only that their browser visited a URL, and any browser can
    visit a URL; a signed webhook is the only statement Dodo actually makes.
    """
    raw = await request.body()
    headers = {
        name: request.headers.get(name, "")
        for name in ("webhook-id", "webhook-signature", "webhook-timestamp")
    }

    try:
        payload = billing.unwrap(raw, headers)
    except billing.BillingError as exc:
        raise_account(accounts.AccountError(exc.status, exc.detail))

    outcome = billing.apply(get_db(), payload, headers["webhook-id"])
    # Always 200 once verified: a non-2xx asks Dodo to retry, and an event this
    # deployment chose to ignore should not be redelivered forever.
    return {"status": outcome}
