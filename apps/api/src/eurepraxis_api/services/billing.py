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
# plan_changed is a grant because it carries the new product, and the grant
# path reads the plan from the product rather than from the event name: an
# upgrade and a downgrade are both "set the pool this product buys". Dodo
# sometimes follows a plan change with subscription.active, which would grant
# the same thing, but relying on that left an upgrade paying Lab prices for a
# Reader pool whenever it did not.
GRANTS = ("subscription.active", "subscription.renewed", "subscription.plan_changed")
# past_due is deliberately absent: it opens a grace period in which the
# customer keeps access, so revoking there would withdraw a pool they are
# still entitled to. on_hold is the event that means the renewal really failed.
REVOKES = ("subscription.cancelled", "subscription.expired", "subscription.on_hold")
#: Events that change nothing about the pool but do change what we can tell the
#: customer: the status, the renewal date, and the ids the portal needs. They
#: are recorded like the rest, and the subscription facts are kept current from
#: them, because a customer in a grace period who is shown nothing has no way
#: to find out why their card failed.
SYNCS = (
    "subscription.updated",
    "subscription.past_due",
    "subscription.paused",
    "subscription.unpaused",
    "subscription.update_payment_method",
    "subscription.failed",
)

FREE_PLAN = "Bench"


class BillingError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


def configured() -> bool:
    """Whether this deployment can both sell a plan and honour the sale.

    The webhook key is as necessary as the API key: without it every delivery
    fails verification, so a customer could pay and never be granted a pool,
    and nothing would look wrong from the outside. A deployment that cannot
    verify a webhook reports its plans as unpurchasable instead of taking
    money it has no way to act on.
    """
    return bool(os.getenv("DODO_PAYMENTS_API_KEY")) and bool(os.getenv("DODO_PAYMENTS_WEBHOOK_KEY"))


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


def start_checkout(
    account: dict[str, Any],
    plan: str,
    return_url: str,
    workspace_id: str | None = None,
) -> str:
    """Open a hosted checkout for a plan and return where to send the customer.

    The account id travels as metadata so the webhook can find the workspace
    again without trusting anything the browser reports. The workspace id
    travels with it because a person may own several, and a pool is bought for
    one of them; the webhook still checks the payer owns it.
    """
    metadata = {"account_id": account["_id"], "plan": plan}
    if workspace_id:
        metadata["workspace_id"] = workspace_id

    session = client().checkout_sessions.create(
        product_cart=[{"product_id": product_for(plan), "quantity": 1}],
        customer={"email": account["email"], "name": account.get("name") or ""},
        metadata=metadata,
        return_url=return_url,
    )
    return session.checkout_url


def portal_link(workspace: dict[str, Any], return_url: str) -> str:
    """A signed link to Dodo's customer portal for this workspace's payer.

    Everything a subscriber needs that this application deliberately does not
    implement lives there: changing a card, downloading invoices, cancelling.
    Re-implementing any of it would mean handling card details, and reading a
    cancellation out of our own UI would still leave Dodo as the system of
    record.

    The link is short-lived and is never stored: it is minted per click.
    """
    customer_id = workspace.get("dodo_customer_id")
    if not customer_id:
        # Either nothing was ever bought for this workspace, or it was bought
        # before the id was being kept. Saying which is not useful to the
        # caller; both mean there is no subscription to manage.
        raise BillingError(404, "This workspace has no subscription to manage.")

    session = client().customers.customer_portal.create(
        customer_id=str(customer_id),
        return_url=return_url or None,
    )
    link = getattr(session, "link", None)
    if not link:
        raise BillingError(502, "The billing portal did not return a link.")
    return str(link)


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


def subscription_facts(payload: dict[str, Any]) -> dict[str, Any]:
    """What an event says about the subscription itself, rather than the pool.

    `customer_id` is the one that matters most: the customer portal cannot be
    opened without it, so a deployment that never stored it leaves subscribers
    with no way to change a card or cancel.
    """
    data = payload.get("data") or {}
    customer = data.get("customer") or {}

    facts: dict[str, Any] = {}
    for key, value in (
        ("dodo_customer_id", customer.get("customer_id")),
        ("dodo_subscription_id", data.get("subscription_id")),
        ("subscription_status", data.get("status")),
        ("next_billing_date", data.get("next_billing_date")),
        ("past_due_ends_at", data.get("past_due_ends_at")),
        ("cancel_at_next_billing_date", data.get("cancel_at_next_billing_date")),
    ):
        # Absent and null are different from false, and a field the event did
        # not mention must not overwrite what an earlier event established.
        if value is not None:
            facts[key] = value
    return facts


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

    if event_type not in GRANTS + REVOKES + SYNCS:
        record(db, webhook_id, event_type, None)
        return "ignored"

    account = account_from(db, payload)
    if account is None:
        # Recorded so a missing workspace is visible rather than retried
        # forever against an account that does not exist.
        record(db, webhook_id, event_type, None)
        return "no account"

    workspace = _workspace_for(db, payload, account)

    facts = subscription_facts(payload)
    if facts:
        db.workspaces.update_one({"_id": workspace["_id"]}, {"$set": facts})

    if event_type in SYNCS:
        # The pool is untouched on purpose. past_due in particular means the
        # customer keeps access until the deadline, so this is the one place
        # that records trouble without withdrawing anything.
        record(db, webhook_id, event_type, account["_id"])
        return "synced"

    if event_type in REVOKES:
        db.workspaces.update_one(
            {"_id": workspace["_id"]},
            {"$set": {"plan": FREE_PLAN, "token_allowance": PLANS[FREE_PLAN]}},
        )
        record(db, webhook_id, event_type, account["_id"])
        return "revoked"

    plan = plan_from(payload)
    if plan is None or plan not in PLANS:
        record(db, webhook_id, event_type, account["_id"])
        return "unknown plan"

    db.workspaces.update_one(
        {"_id": workspace["_id"]},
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


def _workspace_for(db, payload: dict[str, Any], account: dict[str, Any]) -> dict[str, Any]:
    """The workspace a subscription pays for.

    Checkout carries the workspace id, because a person may own several and the
    pool belongs to one of them. Without it the personal workspace is the only
    safe reading: granting a shared pool to a workspace the payer merely
    belongs to would let a member buy for a group they do not own.
    """
    from eurepraxis_api.services import workspaces

    metadata = (payload.get("data") or {}).get("metadata") or {}
    workspace_id = metadata.get("workspace_id")

    if workspace_id:
        found = db.workspaces.find_one({"_id": workspace_id, "owner_id": account["_id"]})
        if found:
            return found

    return workspaces.personal_for(db, account)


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
