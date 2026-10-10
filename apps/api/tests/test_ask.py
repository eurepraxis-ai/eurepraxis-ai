"""Questions about one stage while an investigation is already running."""

from __future__ import annotations

from eurepraxis_api.schemas.research import StageOut
from eurepraxis_api.services.brief import _NoModelError, scripted_ask
from fastapi.testclient import TestClient
from test_accounts import _client, _grant, _use
from test_live import _open


def test_a_waiting_stage_says_it_has_not_reported():
    reply = scripted_ask("Extract", "waiting", "Check claims against those passages", None, [])
    assert "waiting" in reply
    assert "has not reported" in reply
    assert "Check claims" in reply


def test_a_report_is_quoted_when_the_model_is_absent():
    reply = scripted_ask(
        "Ingest",
        "done",
        "Search Europe PMC",
        "2 papers",
        ["Ingest finished. 2 papers"],
    )
    assert "finished" in reply
    assert "Ingest finished. 2 papers" in reply


def test_an_unsigned_question_is_refused():
    response = TestClient(app()).post(
        "/research/run-1/ask",
        json={"stage": "extract", "messages": [{"role": "user", "content": "What is this doing?"}]},
    )
    assert response.status_code == 401


def test_asking_about_a_running_stage_does_not_start_another_run(monkeypatch):
    db = _use(monkeypatch)
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", lambda *args, **kwargs: None)

    async def fake(prompt, system):
        assert "Extract" in prompt
        assert "Check claims" in prompt
        assert "What is this stage doing?" in prompt
        return "Extract is checking claims against the stored passages."

    monkeypatch.setattr("eurepraxis_api.services.brief._complete", fake)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada-ask@lab.com")
    grace = _open(client, "Grace Hopper", "grace-ask@lab.com")
    _grant(db)
    started = client.post(
        "/research",
        json={"seed": "sickle cell disease AND hydroxyurea", "limit": 2},
        headers=ada,
    )
    assert started.status_code == 202
    research_id = started.json()["research_id"]
    charged = started.json()["tokens_charged"]
    db.runs.insert_one(
        {
            "_id": research_id,
            "status": "running",
            "paper_ids": ["paper-1"],
            "stages": [{"name": "extract", "status": "running", "detail": "checking"}],
        }
    )
    hidden = client.post(
        f"/research/{research_id}/ask",
        json=_question(),
        headers=grace,
    )
    assert hidden.status_code == 404

    answer = client.post(f"/research/{research_id}/ask", json=_question(), headers=ada)
    assert answer.status_code == 200
    body = answer.json()
    assert body["source"] == "model"
    assert "checking claims" in body["reply"]
    assert len(db.usage.rows) == 1
    assert db.usage.rows[0]["tokens"] == charged
    assert [row["_id"] for row in db.runs.rows] == [research_id]

    missing = client.post(
        f"/research/{research_id}/ask",
        json={"stage": "not-a-stage", "messages": [{"role": "user", "content": "Hello"}]},
        headers=ada,
    )
    assert missing.status_code == 422


def test_a_missing_model_uses_the_stage_notes(monkeypatch):
    db = _use(monkeypatch)
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", lambda *args, **kwargs: None)

    async def fake(prompt, system):
        raise _NoModelError

    monkeypatch.setattr("eurepraxis_api.services.brief._complete", fake)
    client = _client()
    headers = _open(client, "Mary Jackson", "mary-ask@lab.com")
    _grant(db)
    started = client.post("/research", json={"seed": "hydroxyurea", "limit": 1}, headers=headers)
    research_id = started.json()["research_id"]
    db.runs.insert_one({"_id": research_id, "status": "running", "paper_ids": [], "stages": []})
    answer = client.post(f"/research/{research_id}/ask", json=_question("ingest"), headers=headers)
    assert answer.status_code == 200
    body = answer.json()
    assert body["source"] == "script"
    assert "Ingest" in body["reply"]
    assert "working" in body["reply"]
    assert "Search Europe PMC" in body["reply"]


def test_stage_notes_include_the_work_line():
    stage = StageOut(name="extract", label="Extract", work="Check claims", status="running")
    assert "Check claims" in scripted_ask(stage.label, stage.status, stage.work, None, [])


def _question(stage: str = "extract") -> dict:
    return {"stage": stage, "messages": [{"role": "user", "content": "What is this stage doing?"}]}


def app():
    from eurepraxis_api.main import app as api

    return api
