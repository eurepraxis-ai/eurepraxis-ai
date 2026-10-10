"""Workspaces: a shared pool, and the runs it paid for.

The questions worth asking here are the ones where getting it wrong either
leaks someone else's research or lets a member spend a pool they do not belong
to. Membership is therefore checked on every read, not only on the debit.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from eurepraxis_api.services import workspaces
from test_accounts import _client, _grant, _use


def _open(client, name: str, email: str) -> dict[str, str]:
    created = client.post(
        "/auth/accounts",
        json={"name": name, "email": email, "password": "long-enough"},
    )
    assert created.status_code == 201
    return {"Authorization": f"Bearer {created.json()['access_token']}"}


@pytest.fixture(autouse=True)
def _no_child(monkeypatch):
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", lambda *a, **k: None)


def test_signing_up_opens_a_personal_workspace(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")

    listed = client.get("/workspaces", headers=ada).json()["workspaces"]

    assert len(listed) == 1
    assert listed[0]["personal"] is True
    assert listed[0]["role"] == "owner"
    # Opened on the free tier. A hosted pool is what a plan buys.
    assert listed[0]["plan"] == "Bench"
    assert listed[0]["tokens_remaining"] == 0


def test_a_shared_workspace_starts_with_nothing_bought(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")

    created = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada)
    body = created.json()

    assert created.status_code == 201
    assert body["plan"] == "Bench"
    # A pool is bought for a workspace, and nothing has been bought for this
    # one. Inheriting the owner's personal plan would hand out a second pool.
    assert body["tokens_remaining"] == 0

    listed = client.get("/workspaces", headers=ada).json()["workspaces"]
    assert [w["personal"] for w in listed] == [True, False]


def test_a_run_charged_to_a_shared_pool_is_read_by_the_other_member(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]
    joined = client.post("/workspaces/invites/accept", json={"token": token}, headers=grace)
    assert joined.status_code == 200
    assert joined.json()["role"] == "member"

    # Someone bought the group a plan.
    db.workspaces.update_one({"_id": shared["id"]}, {"$set": {"token_allowance": 6_000_000}})

    started = client.post(
        "/research",
        json={"seed": "sickle cell", "limit": 15, "workspace_id": shared["id"]},
        headers=grace,
    )
    assert started.status_code == 202
    research_id = started.json()["research_id"]

    # The group pool paid, so the group reads it — and Grace's own pool did not.
    assert client.get(f"/research/{research_id}/live", headers=ada).status_code == 200
    assert research_id in [
        item["research_id"]
        for item in client.get("/research", headers=ada).json()["investigations"]
    ]
    assert client.get("/auth/account", headers=grace).json()["tokens_remaining"] == 0
    assert db.usage.rows[0]["workspace_id"] == shared["id"]
    # Kept so a shared pool can show who spent it.
    grace_id = client.get("/auth/account", headers=grace).json()["id"]
    assert db.usage.rows[0]["account_id"] == grace_id


def test_a_personal_run_stays_personal(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")
    _grant(db)

    started = client.post("/research", json={"seed": "sickle cell", "limit": 15}, headers=ada)
    research_id = started.json()["research_id"]

    assert client.get(f"/research/{research_id}/live", headers=grace).status_code == 404
    assert client.get("/research", headers=grace).json()["investigations"] == []


def test_naming_a_workspace_you_do_not_belong_to_is_a_not_found(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()

    spent = client.post(
        "/research",
        json={"seed": "sickle cell", "limit": 1, "workspace_id": shared["id"]},
        headers=grace,
    )
    seen = client.get(f"/workspaces/{shared['id']}/members", headers=grace)
    invented = client.get("/workspaces/ws_nothing/members", headers=grace)

    assert spent.status_code == 404
    assert seen.status_code == 404
    # The same answer either way: telling them apart enumerates workspaces.
    assert invented.status_code == 404
    assert seen.json()["detail"] == invented.json()["detail"]


def test_an_invitation_is_bound_to_the_address_it_was_sent_to(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    mallory = _open(client, "Mallory", "mallory@elsewhere.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]

    refused = client.post("/workspaces/invites/accept", json={"token": token}, headers=mallory)

    assert refused.status_code == 403
    assert client.get(f"/workspaces/{shared['id']}/members", headers=mallory).status_code == 404


def test_an_invitation_is_stored_as_a_digest_and_spent_once(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]

    assert token not in str(db.invites.rows)

    assert (
        client.post("/workspaces/invites/accept", json={"token": token}, headers=grace).status_code
        == 200
    )
    again = client.post("/workspaces/invites/accept", json={"token": token}, headers=grace)
    assert again.status_code == 400


def test_an_expired_invitation_is_refused(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]

    later = workspaces.clock() + workspaces.INVITE_TTL + timedelta(seconds=1)
    monkeypatch.setattr(workspaces, "clock", lambda: later)

    refused = client.post("/workspaces/invites/accept", json={"token": token}, headers=grace)
    assert refused.status_code == 400


def test_only_the_owner_invites_and_the_owner_cannot_be_removed(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]
    client.post("/workspaces/invites/accept", json={"token": token}, headers=grace)

    owner_id = [
        member["account_id"]
        for member in client.get(f"/workspaces/{shared['id']}/members", headers=ada).json()[
            "members"
        ]
        if member["role"] == "owner"
    ][0]
    member_id = [
        member["account_id"]
        for member in client.get(f"/workspaces/{shared['id']}/members", headers=ada).json()[
            "members"
        ]
        if member["role"] == "member"
    ][0]

    by_member = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "someone@lab.com"},
        headers=grace,
    )
    assert by_member.status_code == 403

    # Removing the owner leaves a pool nobody can bill or administer.
    assert (
        client.delete(f"/workspaces/{shared['id']}/members/{owner_id}", headers=ada).status_code
        == 400
    )
    assert (
        client.delete(f"/workspaces/{shared['id']}/members/{member_id}", headers=grace).status_code
        == 403
    )
    assert (
        client.delete(f"/workspaces/{shared['id']}/members/{member_id}", headers=ada).status_code
        == 204
    )
    assert client.get(f"/workspaces/{shared['id']}/members", headers=grace).status_code == 404


def test_a_removed_member_loses_the_runs_they_started(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]
    client.post("/workspaces/invites/accept", json={"token": token}, headers=grace)
    db.workspaces.update_one({"_id": shared["id"]}, {"$set": {"token_allowance": 6_000_000}})

    research_id = client.post(
        "/research",
        json={"seed": "sickle cell", "limit": 15, "workspace_id": shared["id"]},
        headers=grace,
    ).json()["research_id"]
    assert client.get(f"/research/{research_id}/live", headers=grace).status_code == 200

    member_id = [
        member["account_id"]
        for member in client.get(f"/workspaces/{shared['id']}/members", headers=ada).json()[
            "members"
        ]
        if member["role"] == "member"
    ][0]
    client.delete(f"/workspaces/{shared['id']}/members/{member_id}", headers=ada)

    # The run belongs to the pool that paid for it, not to whoever typed it.
    assert client.get(f"/research/{research_id}/live", headers=grace).status_code == 404
    assert client.get(f"/research/{research_id}/live", headers=ada).status_code == 200


def test_a_shared_pool_is_spent_once(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]
    client.post("/workspaces/invites/accept", json={"token": token}, headers=grace)
    db.workspaces.update_one({"_id": shared["id"]}, {"$set": {"token_allowance": 200_000}})

    first = client.post(
        "/research",
        json={"seed": "sickle cell", "limit": 15, "workspace_id": shared["id"]},
        headers=grace,
    )
    second = client.post(
        "/research",
        json={"seed": "thalassaemia", "limit": 15, "workspace_id": shared["id"]},
        headers=ada,
    )

    assert first.status_code == 202
    # Both members draw on the same pool, so the second run finds it empty.
    assert second.status_code == 402
    assert "50,000 remain on the Bench pool" in second.json()["detail"]


def test_an_account_made_before_workspaces_is_migrated_with_its_pool(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")

    # Rewind the account to how it looked before workspaces existed.
    account_id = db.accounts.rows[0]["_id"]
    db.workspaces.rows.clear()
    db.memberships.rows.clear()
    db.accounts.update_one(
        {"_id": account_id},
        {"$set": {"plan": "Lab", "token_allowance": 6_000_000, "tokens_used": 2_000_000}},
    )

    listed = client.get("/workspaces", headers=ada).json()["workspaces"]

    # Carried across, not reset: the account was already charged for what it
    # spent, and not re-granted either.
    assert len(listed) == 1
    assert listed[0]["plan"] == "Lab"
    assert listed[0]["tokens_remaining"] == 4_000_000
    assert client.get("/auth/account", headers=ada).json()["tokens_remaining"] == 4_000_000


def test_only_the_owner_can_open_the_billing_portal(monkeypatch):
    """The portal can cancel a subscription and change a card, so a member who
    merely spends the pool must not reach it."""
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()
    token = client.post(
        f"/workspaces/{shared['id']}/invites",
        json={"email": "grace@lab.com"},
        headers=ada,
    ).json()["invite_token"]
    client.post("/workspaces/invites/accept", json={"token": token}, headers=grace)
    db.workspaces.update_one({"_id": shared["id"]}, {"$set": {"dodo_customer_id": "cus_1"}})

    monkeypatch.setattr(
        "eurepraxis_api.services.billing.portal_link",
        lambda workspace, return_url: "https://portal.test/s/abc",
    )

    by_member = client.post("/billing/portal", json={"workspace_id": shared["id"]}, headers=grace)
    by_owner = client.post("/billing/portal", json={"workspace_id": shared["id"]}, headers=ada)

    assert by_member.status_code == 403
    assert by_owner.status_code == 200
    assert by_owner.json()["portal_url"] == "https://portal.test/s/abc"


def test_a_workspace_with_nothing_bought_has_no_portal_to_open(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")

    refused = client.post("/billing/portal", json={}, headers=ada)

    assert refused.status_code == 404
    assert refused.json()["detail"] == "This workspace has no subscription to manage."


def test_a_stranger_cannot_open_the_portal_for_a_workspace_they_can_name(monkeypatch):
    _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    mallory = _open(client, "Mallory", "mallory@elsewhere.com")

    shared = client.post("/workspaces", json={"name": "Haemoglobin group"}, headers=ada).json()

    refused = client.post("/billing/portal", json={"workspace_id": shared["id"]}, headers=mallory)

    assert refused.status_code == 404


def test_the_subscription_state_reaches_the_workspace_list(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")

    personal = client.get("/workspaces", headers=ada).json()["workspaces"][0]
    assert personal["subscription_status"] is None
    assert personal["manageable"] is False

    db.workspaces.update_one(
        {"_id": personal["id"]},
        {
            "$set": {
                "dodo_customer_id": "cus_1",
                "subscription_status": "past_due",
                "past_due_ends_at": "2026-11-01T00:00:00Z",
            }
        },
    )

    updated = client.get("/workspaces", headers=ada).json()["workspaces"][0]
    assert updated["subscription_status"] == "past_due"
    assert updated["past_due_ends_at"] == "2026-11-01T00:00:00Z"
    # The customer id itself stays server-side; the UI only learns there is
    # something to manage.
    assert updated["manageable"] is True
    assert "dodo_customer_id" not in updated
