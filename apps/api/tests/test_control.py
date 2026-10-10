"""Pause saves a snapshot. Resume continues it. Cancel does not."""

from __future__ import annotations

import json
import tarfile
from datetime import UTC, datetime, timedelta

from eurepraxis_api.services.brief import _NoModelError
from eurepraxis_api.services.live import workspace_brief
from test_accounts import _client, _grant, _use
from test_live import _open

SEED = "sickle cell disease AND hydroxyurea"


def test_pause_saves_a_snapshot_and_resume_does_not_charge(monkeypatch, tmp_path):
    db, client, ada, grace, research_id, spawned, killed = _running(monkeypatch, tmp_path)
    tokens = db.usage.rows[0]["tokens"]

    hidden = client.post(f"/research/{research_id}/pause", headers=grace)
    assert hidden.status_code == 404

    paused = client.post(f"/research/{research_id}/pause", headers=ada)
    assert paused.status_code == 200
    body = paused.json()
    assert body["status"] == "paused"
    assert body["resumable"] is True
    assert body["snapshot"] is True
    assert body["estimate"]["stages_done"] == 1
    assert body["estimate"]["stages_total"] == 14
    assert body["estimate"]["label"].startswith("About")
    assert "Paused" not in body["estimate"]["label"]
    assert body["elapsed_minutes"] == 30
    assert body["stages"][0]["status"] == "done"
    assert body["stages"][1]["status"] == "paused"
    assert killed == [4242]
    assert "pid" not in db.usage.rows[0]
    assert db.usage.rows[0]["tokens"] == tokens
    assert db.usage.rows[0]["resumable"] is True
    assert len(db.usage.rows) == 1

    with tarfile.open(db.usage.rows[0]["snapshot"], "r:gz") as archive:
        manifest = json.load(archive.extractfile("manifest.json"))
        stored = json.load(archive.extractfile("usage.json"))
        names = archive.getnames()
    assert "run.json" in names
    assert "events.json" in names
    assert manifest["status"] == "paused"
    assert manifest["stages_done"] == ["ingest"]
    assert manifest["paused_at_stage"] == "parse"
    assert "pid" not in stored

    downloaded = client.get(f"/research/{research_id}/snapshot", headers=ada)
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"].startswith("application/gzip")
    assert downloaded.content[:2] == b"\x1f\x8b"
    assert client.get(f"/research/{research_id}/snapshot", headers=grace).status_code == 404

    again = client.post(f"/research/{research_id}/pause", headers=ada)
    assert again.status_code == 409

    account_id = db.usage.rows[0]["account_id"]
    facts = workspace_brief(db, account_id)
    assert "1 paused" in facts
    assert "Stages recorded done across those investigations: 1." in facts
    assert "paused at Parse" in facts
    assert research_id in facts

    resumed = client.post(f"/research/{research_id}/resume", headers=ada)
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "running"
    assert resumed.json()["resumable"] is False
    assert spawned == [
        {"question": SEED, "limit": 15, "run_id": research_id, "resume": True},
    ]
    assert db.usage.rows[0]["tokens"] == tokens
    assert db.usage.rows[0]["pid"] == 4242
    assert len(db.usage.rows) == 1
    assert client.post(f"/research/{research_id}/resume", headers=grace).status_code == 404


def test_cancel_is_terminal_and_does_not_refund(monkeypatch, tmp_path):
    db, client, ada, _grace, research_id, spawned, killed = _running(monkeypatch, tmp_path)
    tokens = db.usage.rows[0]["tokens"]

    cancelled = client.post(f"/research/{research_id}/cancel", headers=ada)
    assert cancelled.status_code == 200
    body = cancelled.json()
    assert body["status"] == "cancelled"
    assert body["resumable"] is False
    assert body["estimate"]["label"] == "Cancelled"
    assert killed == [4242]
    assert db.usage.rows[0]["tokens"] == tokens
    assert db.usage.rows[0]["control_status"] == "cancelled"
    assert len(db.usage.rows) == 1
    assert spawned == []

    assert client.post(f"/research/{research_id}/resume", headers=ada).status_code == 409
    assert client.post(f"/research/{research_id}/pause", headers=ada).status_code == 409
    assert db.usage.rows[0]["tokens"] == tokens


def test_a_finished_investigation_cannot_be_paused(monkeypatch, tmp_path):
    db, client, ada, _grace, research_id, _spawned, _killed = _running(monkeypatch, tmp_path)
    db.runs.update_one({"_id": research_id}, {"$set": {"status": "complete"}})

    refused = client.post(f"/research/{research_id}/pause", headers=ada)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "This investigation is not running."


def test_a_snapshot_outside_the_directory_is_rejected(monkeypatch, tmp_path):
    db, client, ada, _grace, research_id, _spawned, _killed = _running(monkeypatch, tmp_path)
    assert client.post(f"/research/{research_id}/pause", headers=ada).status_code == 200
    outside = tmp_path / "leak.tar.gz"
    outside.write_bytes(b"not a snapshot")
    db.usage.update_one({"_id": research_id}, {"$set": {"snapshot": str(outside)}})

    missing = client.post(f"/research/{research_id}/resume", headers=ada)
    assert missing.status_code == 409
    assert missing.json()["detail"] == "The saved snapshot is missing."
    assert client.get(f"/research/{research_id}/snapshot", headers=ada).status_code == 404


def test_resume_before_a_run_exists_starts_without_the_resume_flag(monkeypatch, tmp_path):
    db, client, ada, _grace, research_id, spawned, _killed = _running(
        monkeypatch, tmp_path, with_run=False
    )
    tokens = db.usage.rows[0]["tokens"]

    paused = client.post(f"/research/{research_id}/pause", headers=ada)
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert db.runs.rows == []

    resumed = client.post(f"/research/{research_id}/resume", headers=ada)
    assert resumed.status_code == 200
    assert spawned == [
        {"question": SEED, "limit": 15, "run_id": research_id, "resume": False},
    ]
    assert db.usage.rows[0]["tokens"] == tokens
    assert len(db.usage.rows) == 1


def test_a_failed_resume_stays_paused(monkeypatch, tmp_path):
    db, client, ada, _grace, research_id, _spawned, _killed = _running(monkeypatch, tmp_path)
    assert client.post(f"/research/{research_id}/pause", headers=ada).status_code == 200

    def boom(*_args, **_kwargs):
        raise RuntimeError("no binary")

    monkeypatch.setattr("eurepraxis_api.services.control.spawn", boom)
    refused = client.post(f"/research/{research_id}/resume", headers=ada)
    assert refused.status_code == 503

    live = client.get(f"/research/{research_id}/live", headers=ada)
    assert live.status_code == 200
    assert live.json()["status"] == "paused"
    assert live.json()["resumable"] is True


def test_the_brief_and_the_stage_answer_quote_progress(monkeypatch, tmp_path):
    db, client, ada, _grace, research_id, _spawned, _killed = _running(monkeypatch, tmp_path)
    assert client.post(f"/research/{research_id}/pause", headers=ada).status_code == 200
    captured: list[str] = []

    async def answer(prompt, _system):
        captured.append(prompt)
        return "Parse is paused until you resume."

    monkeypatch.setattr("eurepraxis_api.services.brief._complete", answer)
    asked = client.post(
        f"/research/{research_id}/ask",
        json={"stage": "parse", "messages": [{"role": "user", "content": "How long is left?"}]},
        headers=ada,
    )
    assert asked.status_code == 200
    prompt = captured[0]
    assert "1 of 14 stages are done" in prompt
    assert "minutes" in prompt
    assert "This investigation is paused." in prompt
    assert "Snapshot saved: yes" in prompt
    assert "Can resume: yes" in prompt
    assert "Can resume:" in prompt
    assert research_id in prompt
    assert "paused at Parse" in prompt

    async def missing(_messages, _limit, _workspace=""):
        raise _NoModelError

    monkeypatch.setattr("eurepraxis_api.services.brief._model", missing)
    brief = client.post(
        "/research/brief",
        json={"messages": [{"role": "user", "content": "hydroxyurea"}], "limit": 15},
        headers=ada,
    )
    assert brief.status_code == 200
    assert "You can resume" in brief.json()["reply"]
    assert research_id in brief.json()["reply"]


def test_a_workspace_with_nothing_paused_does_not_invent_a_resume(monkeypatch):
    _use(monkeypatch)

    async def missing(_messages, _limit, _workspace=""):
        raise _NoModelError

    monkeypatch.setattr("eurepraxis_api.services.brief._model", missing)
    client = _client()
    headers = _open(client, "Ada Lovelace", "ada-empty@lab.com")
    brief = client.post(
        "/research/brief",
        json={"messages": [{"role": "user", "content": "hydroxyurea"}], "limit": 15},
        headers=headers,
    )
    assert brief.status_code == 200
    assert "You can resume" not in brief.json()["reply"]
    assert "15" in brief.json()["reply"]


def _running(monkeypatch, tmp_path, *, with_run: bool = True):
    monkeypatch.setenv("EUREPRAXIS_SNAPSHOT_DIR", str(tmp_path / "snaps"))
    db = _use(monkeypatch)
    monkeypatch.setattr("eurepraxis_api.routers.research.spawn", lambda *_args, **_kwargs: None)
    killed: list[int] = []

    def killpg(pid, _sig):
        killed.append(pid)

    monkeypatch.setattr("eurepraxis_api.services.control.os.killpg", killpg)
    spawned: list[dict] = []

    def fake_spawn(question, limit, run_id=None, resume=False):
        spawned.append({"question": question, "limit": limit, "run_id": run_id, "resume": resume})
        return type("Child", (), {"pid": 4242})()

    monkeypatch.setattr("eurepraxis_api.services.control.spawn", fake_spawn)
    client = _client()
    ada = _open(client, "Ada Lovelace", "ada-control@lab.com")
    grace = _open(client, "Grace Hopper", "grace-control@lab.com")
    _grant(db)
    started = client.post(
        "/research",
        json={"seed": f"  {SEED}  ", "limit": 15},
        headers=ada,
    )
    assert started.status_code == 202
    research_id = started.json()["research_id"]
    if with_run:
        db.runs.insert_one(
            {
                "_id": research_id,
                "status": "running",
                "question": SEED,
                "paper_ids": ["paper-1"],
                "stages": [{"name": "ingest", "status": "done", "detail": "1 paper"}],
                "started_at": datetime.now(UTC) - timedelta(minutes=30),
            }
        )
        db.usage.update_one({"_id": research_id}, {"$set": {"pid": 4242}})
    return db, client, ada, grace, research_id, spawned, killed
