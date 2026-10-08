"""Checkout and subscription state, through Dodo Payments.

Plans were published allowances with no way to buy them: every workspace opened
on Reader and nothing was ever charged. This turns a plan into a subscription
and a subscription into a pool.

Two rules shape the rest. A pool is granted only by a verified webhook, never
by the browser returning from checkout — a return URL is a claim the customer
makes and anyone can make it. And `tokens_used` resets on renewal, which
nothing did before: an allowance described as monthly that only ever counted
upward is a one-off allowance with a misleading name.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any, Literal

from eurepraxis_api.services.accounts import PLANS, store

#: Dodo product ids, one per paid plan. Bench is absent on purpose: it is the
#: local tier and has nothing to sell.
PRODUCT_ENV = {
    "Reader": "DODO_PRODUCT_READER",
    "Lab": "DODO_PRODUCT_LAB",
    "Institute": "DODO_PRODUCT_INSTITUTE",
}

#: Falling back to test mode rather than raising keeps a misconfigured
#: deployment from selecting live by accident, which is the costlier mistake.
ENVIRONMENT: Literal["live_mode", "test_mode"] = (
    "live_mode" if os.getenv("DODO_PAYMENTS_ENVIRONMENT") == "live_mode" else "test_mode"
)

#: Events that change what an account may spend. Anything else is recorded and
#: ignored rather than guessed at.
GRANTS = ("subscription.active", "subscription.renewed")
REVOKES = ("subscription.cancelled", "subscription.expired", "subscription.on_hold")

FREE_PLAN = "Bench"


class BillingError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


def configured() -> bool:
    return bool(os.getenv("DODO_PAYMENTS_API_KEY"))


def product_for(plan: str) -> str:
    """The Dodo product behind a plan name."""
    if plan == FREE_PLAN:
        raise BillingError(400, "Bench is the local tier and is not sold.")
    variable = PRODUCT_ENV.get(plan)
    if variable is None:
        raise BillingError(404, f"No plan named {plan}.")

    product = os.getenv(variable)
    if not product:
        raise BillingError(503, f"{plan} is not available for checkout yet.")
    return product


def plan_for(product_id: str) -> str | None:
    """Which plan a product id belongs to, for reading a webhook back."""
    for plan, variable in PRODUCT_ENV.items():
        if os.getenv(variable) and os.getenv(variable) == product_id:
            return plan
    return None


def client():
    from dodopayments import DodoPayments

    if not configured():
        raise BillingError(503, "Checkout is not configured on this deployment.")
    return DodoPayments(
        bearer_token=os.getenv("DODO_PAYMENTS_API_KEY"),
        environment=ENVIRONMENT,
    )


def start_checkout(account: dict[str, Any], plan: str, return_url: str) -> str:
    """Open a hosted checkout for a plan and return where to send the customer.

    The account id travels as metadata so the webhook can find the workspace
    again without trusting anything the browser reports.
    """
    session = client().checkout_sessions.create(
        product_cart=[{"product_id": product_for(plan), "quantity": 1}],
        customer={"email": account["email"], "name": account.get("name") or ""},
        metadata={"account_id": account["_id"], "plan": plan},
        return_url=return_url,
    )
    return session.checkout_url


def already_handled(db, webhook_id: str) -> bool:
    """Whether this delivery has been applied.

    Dodo retries, so the same event arrives more than once. Without this a
    retried renewal would reset a pool a customer had already spent against.
    """
    if not webhook_id:
        return False
    return db.billing_events.find_one({"_id": webhook_id}) is not None


def record(db, webhook_id: str, event_type: str, account_id: str | None) -> None:
    db.billing_events.insert_one(
        {
            "_id": webhook_id,
            "type": event_type,
            "account_id": account_id,
            "at": datetime.now(UTC),
        }
    )


def account_from(db, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Find the workspace an event belongs to.

    Metadata first, because it is what checkout was told. Email is the
    fallback for a subscription created outside this application.
    """
    data = payload.get("data") or {}
    metadata = data.get("metadata") or {}

    account_id = metadata.get("account_id")
    if account_id:
        return db.accounts.find_one({"_id": account_id})

    email = (data.get("customer") or {}).get("email")
    if email:
        return db.accounts.find_one({"email": email.strip().lower()})
    return None


def plan_from(payload: dict[str, Any]) -> str | None:
    data = payload.get("data") or {}
    metadata = data.get("metadata") or {}
    if metadata.get("plan") in PLANS:
        return metadata["plan"]

    product = data.get("product_id")
    return plan_for(product) if product else None


def apply(db, payload: dict[str, Any], webhook_id: str) -> str:
    """Apply a verified event to the workspace it names."""
    event_type = payload.get("type", "")

    if already_handled(db, webhook_id):
        return "duplicate"

    if event_type not in GRANTS + REVOKES:
        record(db, webhook_id, event_type, None)
        return "ignored"

    account = account_from(db, payload)
    if account is None:
        # Recorded so a missing workspace is visible rather than retried
        # forever against an account that does not exist.
        record(db, webhook_id, event_type, None)
        return "no account"

    if event_type in REVOKES:
        db.accounts.update_one(
            {"_id": account["_id"]},
            {"$set": {"plan": FREE_PLAN, "token_allowance": PLANS[FREE_PLAN]}},
        )
        record(db, webhook_id, event_type, account["_id"])
        return "revoked"

    plan = plan_from(payload)
    if plan is None or plan not in PLANS:
        record(db, webhook_id, event_type, account["_id"])
        return "unknown plan"

    db.accounts.update_one(
        {"_id": account["_id"]},
        {
            "$set": {
                "plan": plan,
                "token_allowance": PLANS[plan],
                # The pool is monthly, so the counter starts again. Nothing
                # reset it before, which made a monthly allowance a lifetime one.
                "tokens_used": 0,
                "period_started_at": datetime.now(UTC),
            }
        },
    )
    record(db, webhook_id, event_type, account["_id"])
    return "granted"


def unwrap(body: bytes, headers: dict[str, str]) -> dict[str, Any]:
    """Verify a delivery and return its payload.

    Verification is against the raw bytes: parsing first and re-serialising
    changes them, and the signature is over what was sent.
    """
    try:
        event = client().webhooks.unwrap(body, headers=headers)
    except BillingError:
        raise
    except Exception as exc:  # noqa: BLE001 - anything here is a failed verification
        raise BillingError(401, "Invalid signature.") from exc

    return event if isinstance(event, dict) else event.model_dump()


def database():
    return store()
