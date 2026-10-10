"""The report page shows the stored markdown, and starting a run does not wait."""

from __future__ import annotations

import uuid

from eurepraxis_api.main import app
from fastapi.testclient import TestClient


def test_health_does_not_touch_the_store():
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_start_returns_the_id_handed_to_the_child(monkeypatch):
    seen: dict[str, str] = {}

    def fake_spawn(seed, limit, run_id):
        seen["seed"] = seed
        seen["id"] = run_id

    monkeypatch.setattr("eurepraxis_api.services.accounts.store", lambda: object())
    monkeypatch.setattr(
        "eurepraxis_api.services.accounts.authorize",
        lambda db, header: {"_id": "acct-1"},
    )
    monkeypatch.setattr(
        "eurepraxis_api.services.workspaces.resolve",
        lambda db, account, workspace_id: {"_id": "ws-1", "token_allowance": 1, "plan": "Reader"},
    )
    monkeypatch.setattr(
        "eurepraxis_api.services.workspaces.charge",
        lambda db, workspace, run_id, cost, account_id, **_: 150_000,
    )
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", fake_spawn)
    response = TestClient(app).post(
        "/research",
        json={"seed": "sickle cell", "limit": 2},
        headers={"Authorization": "Bearer test"},
    )

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "accepted"
    assert body["tokens_charged"] == 150_000
    assert body["research_id"] == seen["id"]
    assert seen["seed"] == "sickle cell"
    assert uuid.UUID(body["research_id"]).version == 4


def test_a_missing_run_is_not_found(monkeypatch):
    monkeypatch.setattr("eurepraxis_api.services.accounts.store", lambda: object())
    monkeypatch.setattr("eurepraxis_api.routers.research.fetch_run", lambda db, research_id: None)
    response = TestClient(app).get("/research/run-missing")
    assert response.status_code == 404


def test_report_page_shows_stored_markdown_and_escapes_it(monkeypatch):
    monkeypatch.setattr("eurepraxis_api.services.accounts.store", lambda: object())
    monkeypatch.setattr(
        "eurepraxis_api.routers.research.fetch_report",
        lambda db, research_id: "Hello <script>alert(1)</script>",
    )

    response = TestClient(app).get("/research/run-1/report")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Hello" in response.text
    assert "<script>alert" not in response.text
    assert "&lt;script&gt;" in response.text
