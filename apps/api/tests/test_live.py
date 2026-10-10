"""The workspace list, the live snapshot, and the event stream."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from eurepraxis_api.services.live import remaining_minutes
from fastapi.testclient import TestClient
from test_accounts import _client, _grant, _use


def test_fifteen_papers_start_at_the_planning_range():
    assert remaining_minutes(15, set(), None) == (72, 112)


def test_a_slow_corpus_bends_the_remainder_toward_the_clock():
    done = {"ingest", "parse", "extract"}
    assert remaining_minutes(15, done, 90) == (22, 34)


def test_a_blank_question_is_refused():
    response = TestClient(app()).post("/research", json={"seed": "   ", "limit": 1})
    assert response.status_code == 422


def test_a_workspace_lists_only_its_own_runs_and_keeps_the_question(monkeypatch):
    db = _use(monkeypatch)
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", lambda *args, **kwargs: None)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada@lab.com")
    grace = _open(client, "Grace Hopper", "grace@lab.com")
    _grant(db)

    started = client.post(
        "/research",
        json={"seed": "  sickle cell disease AND hydroxyurea  ", "limit": 15},
        headers=ada,
    )
    assert started.status_code == 202
    research_id = started.json()["research_id"]
    assert db.usage.rows[0]["seed"] == "sickle cell disease AND hydroxyurea"

    client.post("/research", json={"seed": "other question", "limit": 1}, headers=grace)

    listed = client.get("/research", headers=ada)
    assert listed.status_code == 200
    body = listed.json()["investigations"]
    assert [item["research_id"] for item in body] == [research_id]
    assert body[0]["seed"] == "sickle cell disease AND hydroxyurea"
    assert body[0]["status"] == "accepted"
    assert body[0]["estimate"]["low_minutes"] == 72
    assert body[0]["estimate"]["high_minutes"] == 112
    assert "left" in body[0]["estimate"]["label"]

    hidden = client.get(f"/research/{research_id}/live", headers=grace)
    assert hidden.status_code == 404

    db.runs.insert_one(
        {
            "_id": research_id,
            "question": "sickle cell disease AND hydroxyurea",
            "status": "running",
            "paper_ids": ["paper-1", "paper-2"],
            "stages": [{"name": "ingest", "status": "done", "detail": "2 papers"}],
            "started_at": datetime.now(UTC) - timedelta(minutes=90),
        }
    )
    db.events.insert_one(
        {
            "event": "DocumentRetrieved",
            "research_id": research_id,
            "stage": "ingest",
            "status": "done",
            "detail": "2 papers",
            "timestamp": datetime.now(UTC),
        }
    )

    live = client.get(f"/research/{research_id}/live", headers=ada)
    assert live.status_code == 200
    snapshot = live.json()
    assert snapshot["status"] == "running"
    assert snapshot["papers"] == 2
    assert snapshot["stages"][0]["status"] == "done"
    assert snapshot["stages"][0]["detail"] == "2 papers"
    assert snapshot["stages"][1]["status"] == "running"
    assert snapshot["events"][0]["sentence"] == "Ingest finished. 2 papers"
    assert snapshot["report_ready"] is False
    assert client.get("/research").status_code == 401


def test_the_event_stream_ends_when_the_run_is_finished(monkeypatch):
    db = _use(monkeypatch)
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", lambda *args, **kwargs: None)
    client = _client()
    header = _open(client, "Ada Lovelace", "ada@lab.com")
    _grant(db)
    started = client.post(
        "/research",
        json={"seed": "sickle cell", "limit": 2},
        headers=header,
    )
    research_id = started.json()["research_id"]
    db.runs.insert_one(
        {
            "_id": research_id,
            "status": "complete",
            "paper_ids": [],
            "stages": [{"name": "report", "status": "done"}],
        }
    )

    with client.stream("GET", f"/research/{research_id}/events", headers=header) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())

    assert "event: research" in body
    assert '"status":"complete"' in body


def app():
    from eurepraxis_api.main import app as api

    return api


def _open(client: TestClient, name: str, email: str) -> dict[str, str]:
    created = client.post(
        "/auth/accounts",
        json={"name": name, "email": email, "password": "long-enough"},
    )
    assert created.status_code == 201
    return {"Authorization": f"Bearer {created.json()['access_token']}"}
