"""Accounts, access tokens, and the hosted tokens a run spends."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta

from eurepraxis_api.main import app
from eurepraxis_api.services import accounts
from fastapi.testclient import TestClient


class MemoryCollection:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def find_one(self, query: dict):
        for row in self.rows:
            if _matches(row, query):
                return copy.deepcopy(row)
        return None

    def find(self, query: dict | None = None):
        query = query or {}
        return [copy.deepcopy(row) for row in self.rows if _matches(row, query)]

    def insert_one(self, doc: dict) -> None:
        self.rows.append(copy.deepcopy(doc))

    def update_one(self, query: dict, update: dict, upsert: bool = False) -> None:
        for row in self.rows:
            if _matches(row, query):
                _apply(row, update)
                return
        if upsert:
            # The matched fields identify the new row, as Mongo does.
            row = {k: v for k, v in query.items() if not isinstance(v, dict)}
            _apply(row, update)
            row.update(update.get("$setOnInsert", {}))
            self.rows.append(row)

    def delete_one(self, query: dict) -> None:
        for index, row in enumerate(self.rows):
            if _matches(row, query):
                self.rows.pop(index)
                return

    def delete_many(self, query: dict) -> None:
        self.rows = [row for row in self.rows if not _matches(row, query)]

    def find_one_and_update(self, query: dict, update: dict, return_document=None):
        for row in self.rows:
            if _matches(row, query):
                _apply(row, update)
                return copy.deepcopy(row)
        return None

    def find_one_and_delete(self, query: dict):
        for index, row in enumerate(self.rows):
            if _matches(row, query):
                return copy.deepcopy(self.rows.pop(index))
        return None

    def create_index(self, *args, **kwargs) -> None:
        return None


class MemoryDB:
    def __init__(self) -> None:
        self.accounts = MemoryCollection()
        self.sessions = MemoryCollection()
        self.password_resets = MemoryCollection()
        self.usage = MemoryCollection()
        self.chats = MemoryCollection()
        self.runs = MemoryCollection()
        self.events = MemoryCollection()
        self.reports = MemoryCollection()
        # A pool belongs to a workspace, and a run is read by its members.
        self.workspaces = MemoryCollection()
        self.memberships = MemoryCollection()
        self.invites = MemoryCollection()
        self.billing_events = MemoryCollection()


# Every operator the code under test actually uses. Anything else raises:
# a fake that silently matches an operator it does not implement reports a
# query as working when it would return the wrong rows against Mongo.
_OPERATORS = {
    "$lte": lambda value, want: value is not None and value <= want,
    "$gt": lambda value, want: value is not None and value > want,
    "$in": lambda value, want: value in want,
    "$ne": lambda value, want: value != want,
}


def _matches(row: dict, query: dict) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(_matches(row, clause) for clause in expected):
                return False
            continue
        value = row.get(key)
        if isinstance(expected, dict):
            for operator, want in expected.items():
                if operator not in _OPERATORS:
                    raise NotImplementedError(f"MemoryCollection does not support {operator}")
                if not _OPERATORS[operator](value, want):
                    return False
        elif value != expected:
            return False
    return True


def _apply(row: dict, update: dict) -> None:
    for key, value in update.get("$set", {}).items():
        row[key] = value
    for key, value in update.get("$inc", {}).items():
        row[key] = row.get(key, 0) + value
    for key in update.get("$unset", {}):
        row.pop(key, None)


def _use(monkeypatch) -> MemoryDB:
    db = MemoryDB()
    monkeypatch.setattr(accounts, "store", lambda: db)
    return db


def _client() -> TestClient:
    return TestClient(app)


def _grant(db, plan: str = "Reader", workspace_id: str | None = None) -> None:
    """Give a workspace the pool a subscription would have bought.

    An account opens on Bench with no hosted pool, so a test that starts a
    hosted run has to buy one first. Written straight to the workspace rather
    than driven through a webhook: these tests are about what a funded run
    does, and the granting itself is covered in test_billing.
    """
    query = {"_id": workspace_id} if workspace_id else {"personal": True}
    for row in db.workspaces.find(query):
        db.workspaces.update_one(
            {"_id": row["_id"]},
            {"$set": {"plan": plan, "token_allowance": accounts.PLANS[plan], "tokens_used": 0}},
        )


def test_password_hash_verifies_and_does_not_keep_the_password():
    stored = accounts.hash_password("long-enough")
    assert accounts.verify_password("long-enough", stored)
    assert not accounts.verify_password("other-password", stored)
    assert "long-enough" not in stored


def test_password_rounds_follow_the_environment(monkeypatch):
    monkeypatch.delenv("EUREPRAXIS_PASSWORD_ROUNDS", raising=False)
    assert accounts.password_rounds() == accounts.PBKDF2_ROUNDS


def test_create_account_stores_a_hash_and_returns_one_access_token(monkeypatch):
    db = _use(monkeypatch)
    response = _client().post(
        "/auth/accounts",
        json={"name": " Kofi Mensah ", "email": "Ada@Lab.com", "password": "long-enough"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"].startswith("ep_")
    assert body["account"]["email"] == "ada@lab.com"
    assert body["account"]["name"] == "Kofi Mensah"
    # Bench: the free tier runs locally against the customer's own key, and a
    # hosted pool is what a plan buys.
    assert body["account"]["plan"] == "Bench"
    assert body["account"]["tokens_remaining"] == 0
    assert "password" not in response.text
    stored = db.accounts.rows[0]
    assert stored["password_hash"] != "long-enough"
    assert accounts.verify_password("long-enough", stored["password_hash"])
    assert db.sessions.rows[0]["_id"] == accounts.digest(body["access_token"])
    assert body["access_token"] not in str(db.sessions.rows)


def test_duplicate_email_and_a_bad_password_are_refused(monkeypatch):
    _use(monkeypatch)
    client = _client()
    created = client.post(
        "/auth/accounts",
        json={"name": "Kofi Mensah", "email": "ada@lab.com", "password": "long-enough"},
    )
    assert created.status_code == 201

    again = client.post(
        "/auth/accounts",
        json={"name": "Ada Lab", "email": "ADA@lab.com", "password": "long-enough"},
    )
    short = client.post(
        "/auth/accounts",
        json={"name": "1", "email": "ada@lab", "password": "short"},
    )
    wrong = client.post(
        "/auth/login",
        json={"email": "ada@lab.com", "password": "wrong-password"},
    )

    assert again.status_code == 409
    assert again.json()["detail"] == "A workspace already uses that email."
    assert short.status_code == 422
    assert short.json()["detail"]["errors"]["name"] == (
        "Use letters, spaces, hyphens, or apostrophes."
    )
    assert short.json()["detail"]["errors"]["password"] == "Use at least 8 characters."
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "No workspace matches that email."


def test_login_issues_a_bearer_that_reads_the_account(monkeypatch):
    _use(monkeypatch)
    client = _client()
    client.post(
        "/auth/accounts",
        json={"name": "Kofi Mensah", "email": "ada@lab.com", "password": "long-enough"},
    )
    signed = client.post(
        "/auth/login",
        json={"email": "ada@lab.com", "password": "long-enough"},
    )
    token = signed.json()["access_token"]
    account = client.get("/auth/account", headers={"Authorization": f"Bearer {token}"})

    assert signed.status_code == 200
    assert account.status_code == 200
    assert account.json()["email"] == "ada@lab.com"

    client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
    after = client.get("/auth/account", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401


def test_forgot_password_hides_whether_the_address_exists(monkeypatch):
    _use(monkeypatch)
    client = _client()
    client.post(
        "/auth/accounts",
        json={"name": "Kofi Mensah", "email": "ada@lab.com", "password": "long-enough"},
    )
    known = client.post("/auth/forgot-password", json={"email": "ada@lab.com"})
    unknown = client.post("/auth/forgot-password", json={"email": "missing@lab.com"})

    assert known.status_code == 200
    assert known.json() == unknown.json()
    assert "reset_token" not in known.json()


def test_an_exposed_reset_token_replaces_the_password_and_old_sessions(monkeypatch):
    db = _use(monkeypatch)
    monkeypatch.setattr(accounts, "expose_reset_tokens", lambda: True)
    client = _client()
    created = client.post(
        "/auth/accounts",
        json={"name": "Kofi Mensah", "email": "ada@lab.com", "password": "long-enough"},
    )
    old_token = created.json()["access_token"]
    prepared = client.post("/auth/forgot-password", json={"email": "ada@lab.com"})
    reset_token = prepared.json()["reset_token"]
    reset = client.post(
        "/auth/reset-password",
        json={"token": reset_token, "password": "newer-password"},
    )
    new_token = reset.json()["access_token"]

    assert reset.status_code == 200
    old_session = client.get("/auth/account", headers={"Authorization": f"Bearer {old_token}"})
    new_session = client.get("/auth/account", headers={"Authorization": f"Bearer {new_token}"})
    assert old_session.status_code == 401
    assert new_session.status_code == 200
    assert (
        client.post(
            "/auth/login",
            json={"email": "ada@lab.com", "password": "long-enough"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login",
            json={"email": "ada@lab.com", "password": "newer-password"},
        ).status_code
        == 200
    )
    reused = client.post(
        "/auth/reset-password",
        json={"token": reset_token, "password": "third-password"},
    )
    assert reused.status_code == 400
    assert db.password_resets.rows == []


def test_an_expired_reset_token_is_refused(monkeypatch):
    _use(monkeypatch)
    moment = datetime(2026, 10, 6, tzinfo=UTC)
    monkeypatch.setattr(accounts, "clock", lambda: moment)
    monkeypatch.setattr(accounts, "expose_reset_tokens", lambda: True)
    client = _client()
    client.post(
        "/auth/accounts",
        json={"name": "Kofi Mensah", "email": "ada@lab.com", "password": "long-enough"},
    )
    prepared = client.post("/auth/forgot-password", json={"email": "ada@lab.com"})
    monkeypatch.setattr(accounts, "clock", lambda: moment + timedelta(hours=2))
    refused = client.post(
        "/auth/reset-password",
        json={"token": prepared.json()["reset_token"], "password": "newer-password"},
    )
    assert refused.status_code == 400
    assert refused.json()["detail"] == "That reset link is not valid."


def test_a_hosted_run_debits_the_pool_and_stops_when_it_is_empty(monkeypatch):
    db = _use(monkeypatch)
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", lambda seed, limit, run_id: None)
    client = _client()
    created = client.post(
        "/auth/accounts",
        json={"name": "Kofi Mensah", "email": "ada@lab.com", "password": "long-enough"},
    )
    header = {"Authorization": f"Bearer {created.json()['access_token']}"}

    assert client.post("/research", json={"seed": "sickle cell", "limit": 15}).status_code == 401

    # Nothing bought yet, so there is nothing to spend.
    broke = client.post("/research", json={"seed": "sickle cell", "limit": 15}, headers=header)
    assert broke.status_code == 402
    assert "0 remain on the Bench pool" in broke.json()["detail"]

    _grant(db)

    started = client.post("/research", json={"seed": "sickle cell", "limit": 15}, headers=header)
    assert started.status_code == 202
    assert started.json()["tokens_charged"] == 150_000
    assert db.usage.rows[0]["tokens"] == 150_000
    assert db.usage.rows[0]["account_id"] == created.json()["account"]["id"]
    assert client.get("/auth/account", headers=header).json()["tokens_remaining"] == 850_000

    emptied = client.post("/research", json={"seed": "sickle cell", "limit": 85}, headers=header)
    assert emptied.status_code == 202
    blocked = client.post("/research", json={"seed": "sickle cell", "limit": 1}, headers=header)
    assert blocked.status_code == 402
    assert "0 remain on the Reader pool" in blocked.json()["detail"]
    # The pool is the personal workspace's, not the person's.
    assert db.workspaces.rows[0]["tokens_used"] == 1_000_000
    assert db.workspaces.rows[0]["personal"] is True


def test_a_run_that_does_not_start_returns_the_tokens(monkeypatch):
    db = _use(monkeypatch)

    def fail(seed, limit, run_id):
        raise OSError("binary missing")

    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", fail)
    client = _client()
    created = client.post(
        "/auth/accounts",
        json={"name": "Kofi Mensah", "email": "ada@lab.com", "password": "long-enough"},
    )
    header = {"Authorization": f"Bearer {created.json()['access_token']}"}
    _grant(db)
    response = client.post("/research", json={"seed": "sickle cell", "limit": 15}, headers=header)

    assert response.status_code == 503
    assert db.workspaces.rows[0]["tokens_used"] == 0
    assert db.usage.rows == []
