"""The webhook is the only thing that grants a pool, so its logic is the part
worth testing hardest. A bug here either gives away twenty million tokens or
charges someone for nothing."""

from __future__ import annotations

import pytest
from eurepraxis_api.services import billing
from eurepraxis_api.services.accounts import PLANS


class FakeCollection:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def find_one(self, query):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                return row
        return None

    def insert_one(self, doc):
        self.rows.append(dict(doc))

    def update_one(self, query, update):
        row = self.find_one(query)
        if row is not None:
            row.update(update.get("$set", {}))


class FakeDb:
    def __init__(self, accounts):
        self.accounts = FakeCollection(accounts)
        self.billing_events = FakeCollection()


@pytest.fixture
def db():
    return FakeDb(
        [
            {
                "_id": "acct_1",
                "email": "ada@lab.com",
                "name": "Ada",
                "plan": "Bench",
                "token_allowance": 0,
                "tokens_used": 400_000,
            }
        ]
    )


@pytest.fixture(autouse=True)
def products(monkeypatch):
    monkeypatch.setenv("DODO_PRODUCT_READER", "pdt_reader")
    monkeypatch.setenv("DODO_PRODUCT_LAB", "pdt_lab")
    monkeypatch.delenv("DODO_PRODUCT_INSTITUTE", raising=False)


def grant(product="pdt_lab", account_id="acct_1", plan=None, kind="subscription.active"):
    data = {"product_id": product, "metadata": {"account_id": account_id}}
    if plan:
        data["metadata"]["plan"] = plan
    return {"type": kind, "data": data}


def test_a_misconfigured_environment_cannot_select_live(monkeypatch):
    # Defaulting the other way makes a typo charge real cards.
    import importlib

    monkeypatch.delenv("DODO_PAYMENTS_ENVIRONMENT", raising=False)
    assert importlib.reload(billing).ENVIRONMENT == "test_mode"

    monkeypatch.setenv("DODO_PAYMENTS_ENVIRONMENT", "live")
    assert importlib.reload(billing).ENVIRONMENT == "test_mode"

    monkeypatch.setenv("DODO_PAYMENTS_ENVIRONMENT", "live_mode")
    assert importlib.reload(billing).ENVIRONMENT == "live_mode"
    monkeypatch.delenv("DODO_PAYMENTS_ENVIRONMENT", raising=False)
    importlib.reload(billing)


def test_the_free_tier_is_not_for_sale():
    with pytest.raises(billing.BillingError) as refused:
        billing.product_for("Bench")

    assert refused.value.status == 400


def test_a_plan_without_a_product_is_unavailable_not_missing():
    # Institute exists as a plan; it just has no product configured yet.
    with pytest.raises(billing.BillingError) as refused:
        billing.product_for("Institute")

    assert refused.value.status == 503


def test_a_granted_subscription_sets_the_pool_and_resets_the_counter(db):
    outcome = billing.apply(db, grant(), "wh_1")

    account = db.accounts.find_one({"_id": "acct_1"})
    assert outcome == "granted"
    assert account["plan"] == "Lab"
    assert account["token_allowance"] == PLANS["Lab"]
    # The pool is monthly. Nothing reset this before, which quietly made a
    # monthly allowance a lifetime one.
    assert account["tokens_used"] == 0


def test_a_renewal_starts_the_month_again(db):
    billing.apply(db, grant(), "wh_1")
    db.accounts.find_one({"_id": "acct_1"})["tokens_used"] = 5_000_000

    billing.apply(db, grant(kind="subscription.renewed"), "wh_2")

    assert db.accounts.find_one({"_id": "acct_1"})["tokens_used"] == 0


def test_a_redelivered_event_changes_nothing(db):
    """Dodo retries. A replayed renewal would otherwise refill a pool the
    customer had already spent."""
    billing.apply(db, grant(), "wh_1")
    db.accounts.find_one({"_id": "acct_1"})["tokens_used"] = 2_000_000

    assert billing.apply(db, grant(kind="subscription.renewed"), "wh_1") == "duplicate"
    assert db.accounts.find_one({"_id": "acct_1"})["tokens_used"] == 2_000_000


def test_cancellation_returns_the_workspace_to_the_free_tier(db):
    billing.apply(db, grant(), "wh_1")

    billing.apply(db, grant(kind="subscription.cancelled"), "wh_2")

    account = db.accounts.find_one({"_id": "acct_1"})
    assert account["plan"] == "Bench"
    assert account["token_allowance"] == 0


def test_a_held_subscription_revokes_access(db):
    # on_hold means the renewal failed and access is withdrawn.
    billing.apply(db, grant(), "wh_1")
    billing.apply(db, grant(kind="subscription.on_hold"), "wh_2")

    assert db.accounts.find_one({"_id": "acct_1"})["plan"] == "Bench"


def test_an_event_naming_no_workspace_is_recorded_not_retried(db):
    outcome = billing.apply(db, grant(account_id="acct_missing"), "wh_1")

    assert outcome == "no account"
    assert db.billing_events.find_one({"_id": "wh_1"}) is not None


def test_an_unrelated_event_is_ignored(db):
    assert billing.apply(db, {"type": "payment.succeeded", "data": {}}, "wh_1") == "ignored"
    assert db.accounts.find_one({"_id": "acct_1"})["plan"] == "Bench"


def test_the_workspace_is_found_by_email_when_metadata_is_absent(db):
    payload = {
        "type": "subscription.active",
        "data": {"product_id": "pdt_reader", "customer": {"email": "Ada@Lab.com"}},
    }

    assert billing.apply(db, payload, "wh_1") == "granted"
    assert db.accounts.find_one({"_id": "acct_1"})["plan"] == "Reader"


def test_a_product_this_deployment_does_not_know_grants_nothing(db):
    outcome = billing.apply(db, grant(product="pdt_someone_elses"), "wh_1")

    assert outcome == "unknown plan"
    assert db.accounts.find_one({"_id": "acct_1"})["plan"] == "Bench"
