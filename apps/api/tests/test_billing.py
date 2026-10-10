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

    def create_index(self, *args, **kwargs):
        return None


class FakeDb:
    def __init__(self, accounts):
        self.accounts = FakeCollection(accounts)
        self.billing_events = FakeCollection()
        # A subscription pays for a workspace. The account is only who signed.
        self.workspaces = FakeCollection()
        self.memberships = FakeCollection()


def pool(db, account_id="acct_1"):
    """The workspace the grant landed on."""
    return db.workspaces.find_one({"owner_id": account_id})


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

    workspace = pool(db)
    assert outcome == "granted"
    assert workspace["plan"] == "Lab"
    assert workspace["token_allowance"] == PLANS["Lab"]
    # The pool is monthly. Nothing reset this before, which quietly made a
    # monthly allowance a lifetime one.
    assert workspace["tokens_used"] == 0


def test_a_renewal_starts_the_month_again(db):
    billing.apply(db, grant(), "wh_1")
    pool(db)["tokens_used"] = 5_000_000

    billing.apply(db, grant(kind="subscription.renewed"), "wh_2")

    assert pool(db)["tokens_used"] == 0


def test_a_redelivered_event_changes_nothing(db):
    """Dodo retries. A replayed renewal would otherwise refill a pool the
    customer had already spent."""
    billing.apply(db, grant(), "wh_1")
    pool(db)["tokens_used"] = 2_000_000

    assert billing.apply(db, grant(kind="subscription.renewed"), "wh_1") == "duplicate"
    assert pool(db)["tokens_used"] == 2_000_000


def test_cancellation_returns_the_workspace_to_the_free_tier(db):
    billing.apply(db, grant(), "wh_1")

    billing.apply(db, grant(kind="subscription.cancelled"), "wh_2")

    workspace = pool(db)
    assert workspace["plan"] == "Bench"
    assert workspace["token_allowance"] == 0


def test_a_held_subscription_revokes_access(db):
    # on_hold means the renewal failed and access is withdrawn.
    billing.apply(db, grant(), "wh_1")
    billing.apply(db, grant(kind="subscription.on_hold"), "wh_2")

    assert pool(db)["plan"] == "Bench"


def test_an_event_naming_no_workspace_is_recorded_not_retried(db):
    outcome = billing.apply(db, grant(account_id="acct_missing"), "wh_1")

    assert outcome == "no account"
    assert db.billing_events.find_one({"_id": "wh_1"}) is not None


def test_an_unrelated_event_is_ignored(db):
    assert billing.apply(db, {"type": "payment.succeeded", "data": {}}, "wh_1") == "ignored"
    # Ignored early, so no workspace was even looked up.
    assert db.workspaces.rows == []
    assert db.accounts.find_one({"_id": "acct_1"})["plan"] == "Bench"


def test_the_workspace_is_found_by_email_when_metadata_is_absent(db):
    payload = {
        "type": "subscription.active",
        "data": {"product_id": "pdt_reader", "customer": {"email": "Ada@Lab.com"}},
    }

    assert billing.apply(db, payload, "wh_1") == "granted"
    assert pool(db)["plan"] == "Reader"


def test_a_product_this_deployment_does_not_know_grants_nothing(db):
    outcome = billing.apply(db, grant(product="pdt_someone_elses"), "wh_1")

    assert outcome == "unknown plan"
    # The workspace was created to be charged, and kept the free plan.
    assert pool(db)["plan"] == "Bench"


def _workspace(account_id="acct_1", workspace_id="ws_group"):
    return {
        "_id": workspace_id,
        "name": "Haemoglobin group",
        "owner_id": account_id,
        "plan": "Bench",
        "token_allowance": 0,
        "tokens_used": 0,
        "personal": False,
    }


def test_a_subscription_bought_for_a_group_grants_the_group(db):
    db.workspaces.insert_one(_workspace())
    payload = grant()
    payload["data"]["metadata"]["workspace_id"] = "ws_group"

    assert billing.apply(db, payload, "wh_1") == "granted"
    assert db.workspaces.find_one({"_id": "ws_group"})["plan"] == "Lab"
    # The pool went where it was bought, so the payer's own stayed on the free
    # tier rather than quietly collecting a second one.
    assert pool(db) is db.workspaces.find_one({"_id": "ws_group"})


def test_a_subscription_naming_a_workspace_the_payer_does_not_own_grants_their_own(db):
    db.workspaces.insert_one(_workspace(account_id="acct_someone_else", workspace_id="ws_theirs"))
    payload = grant()
    payload["data"]["metadata"]["workspace_id"] = "ws_theirs"

    assert billing.apply(db, payload, "wh_1") == "granted"
    # Otherwise paying for the cheapest plan would upgrade any workspace whose
    # id you could name.
    assert db.workspaces.find_one({"_id": "ws_theirs"})["plan"] == "Bench"
    assert db.workspaces.find_one({"owner_id": "acct_1"})["plan"] == "Lab"


def test_an_upgrade_grants_the_pool_the_new_plan_buys(db):
    billing.apply(db, grant(product="pdt_reader"), "wh_1")
    assert pool(db)["token_allowance"] == PLANS["Reader"]
    pool(db)["tokens_used"] = 900_000

    upgraded = billing.apply(db, grant(product="pdt_lab", kind="subscription.plan_changed"), "wh_2")

    # Ignoring this event left someone paying Lab prices for a Reader pool.
    assert upgraded == "granted"
    assert pool(db)["plan"] == "Lab"
    assert pool(db)["token_allowance"] == PLANS["Lab"]
    assert pool(db)["tokens_used"] == 0


def test_a_downgrade_lowers_the_pool(db):
    billing.apply(db, grant(product="pdt_lab"), "wh_1")

    billing.apply(db, grant(product="pdt_reader", kind="subscription.plan_changed"), "wh_2")

    assert pool(db)["token_allowance"] == PLANS["Reader"]


def test_a_grace_period_records_trouble_without_withdrawing_the_pool(db):
    """past_due means the renewal failed and the customer still has until the
    deadline. Revoking here would take back a pool they are entitled to; the
    on_hold that follows an unrecovered failure is what revokes. But it must
    still be recorded, or a customer whose card failed is shown nothing."""
    billing.apply(db, grant(), "wh_1")
    payload = grant(kind="subscription.past_due")
    payload["data"]["status"] = "past_due"
    payload["data"]["past_due_ends_at"] = "2026-11-01T00:00:00Z"

    outcome = billing.apply(db, payload, "wh_2")

    assert outcome == "synced"
    assert pool(db)["plan"] == "Lab"
    assert pool(db)["token_allowance"] == PLANS["Lab"]
    assert pool(db)["subscription_status"] == "past_due"
    assert pool(db)["past_due_ends_at"] == "2026-11-01T00:00:00Z"


def test_every_subscription_event_is_acknowledged_and_remembered(db):
    # Dodo redelivers anything that does not return 2xx, so an event that
    # changes no pool still has to be acknowledged and recorded.
    for index, kind in enumerate(
        (
            "subscription.updated",
            "subscription.paused",
            "subscription.unpaused",
            "subscription.failed",
            "subscription.update_payment_method",
        )
    ):
        webhook_id = f"wh_synced_{index}"
        assert billing.apply(db, grant(kind=kind), webhook_id) == "synced"
        assert db.billing_events.find_one({"_id": webhook_id}) is not None


def test_an_event_about_nothing_this_handler_knows_touches_no_workspace(db):
    assert billing.apply(db, {"type": "payment.succeeded", "data": {}}, "wh_1") == "ignored"
    assert db.workspaces.rows == []


def test_the_identifiers_the_portal_needs_are_kept(db):
    payload = grant()
    payload["data"]["customer"] = {"customer_id": "cus_1", "email": "ada@lab.com"}
    payload["data"]["subscription_id"] = "sub_1"
    payload["data"]["status"] = "active"
    payload["data"]["next_billing_date"] = "2026-11-08T00:00:00Z"

    billing.apply(db, payload, "wh_1")

    # Without the customer id there is no way to open the portal, so a
    # subscriber would have no way to change a card or cancel.
    assert pool(db)["dodo_customer_id"] == "cus_1"
    assert pool(db)["dodo_subscription_id"] == "sub_1"
    assert pool(db)["next_billing_date"] == "2026-11-08T00:00:00Z"


def test_a_later_event_does_not_erase_what_it_does_not_mention(db):
    payload = grant()
    payload["data"]["customer"] = {"customer_id": "cus_1", "email": "ada@lab.com"}
    payload["data"]["next_billing_date"] = "2026-11-08T00:00:00Z"
    billing.apply(db, payload, "wh_1")

    # A sparse event, as subscription.updated often is.
    thin = grant(kind="subscription.updated")
    thin["data"]["status"] = "active"
    billing.apply(db, thin, "wh_2")

    assert pool(db)["dodo_customer_id"] == "cus_1"
    assert pool(db)["next_billing_date"] == "2026-11-08T00:00:00Z"


def test_a_workspace_with_no_subscription_has_no_portal(db):
    with pytest.raises(billing.BillingError) as refused:
        billing.portal_link(_workspace(), "https://example.test/home/settings")

    assert refused.value.status == 404


def test_the_portal_link_is_minted_for_the_stored_customer(monkeypatch, db):
    seen = {}

    class FakePortal:
        def create(self, customer_id, return_url=None):
            seen["customer_id"] = customer_id
            seen["return_url"] = return_url
            return type("Session", (), {"link": "https://portal.test/s/abc"})()

    class FakeClient:
        customers = type("Customers", (), {"customer_portal": FakePortal()})()

    monkeypatch.setattr(billing, "client", lambda: FakeClient())
    workspace = _workspace() | {"dodo_customer_id": "cus_1"}

    link = billing.portal_link(workspace, "https://example.test/home/settings")

    assert link == "https://portal.test/s/abc"
    assert seen["customer_id"] == "cus_1"
    assert seen["return_url"] == "https://example.test/home/settings"


def test_a_deployment_that_cannot_verify_a_webhook_does_not_sell(monkeypatch):
    """Otherwise a customer pays, the webhook fails verification, and no pool
    is ever granted — with nothing visibly wrong from the outside."""
    monkeypatch.setenv("DODO_PAYMENTS_API_KEY", "sk_test")
    monkeypatch.delenv("DODO_PAYMENTS_WEBHOOK_KEY", raising=False)
    assert billing.configured() is False

    monkeypatch.setenv("DODO_PAYMENTS_WEBHOOK_KEY", "whsec_test")
    assert billing.configured() is True
