"""Saved briefings can be listed and continued without starting a search."""

from __future__ import annotations

from eurepraxis_api.services.brief import BriefUnavailableError, _NoModelError
from fastapi.testclient import TestClient
from test_accounts import _client, _use
from test_live import _open


def _json_reply(title: str | None = None, ready: bool = False) -> str:
    name = "null" if title is None else f'"{title}"'
    seed = '"sickle AND hydroxyurea"' if ready else "null"
    flag = "true" if ready else "false"
    return (
        '{"reply":"What should this settle?","ready":'
        f"{flag},"
        f'"seed":{seed},"limit":15,"notes":[],"title":{name},'
        '"suggestions":["What limits the trials?"]}'
    )


def test_a_briefing_is_saved_and_can_be_continued(monkeypatch):
    db = _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        assert limit == 15
        title = None if len(messages) == 1 else "Hydroxyurea in sickle cell"
        ready = len(messages) > 1
        return _json_reply(title, ready)

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    headers = _open(client, "Ada Lovelace", "ada-chat@lab.com")
    started = client.post(
        "/research/chats",
        json={"content": "hydroxyurea in sickle cell disease", "limit": 15},
        headers=headers,
    )
    assert started.status_code == 200
    body = started.json()
    assert body["title"] is None
    assert body["messages"][0]["content"] == "hydroxyurea in sickle cell disease"
    assert body["messages"][1]["role"] == "assistant"
    assert db.usage.rows == []
    assert db.runs.rows == []

    continued = client.post(
        f"/research/chats/{body['chat_id']}",
        json={"content": "Crises in adults.", "limit": 15},
        headers=headers,
    )
    assert continued.status_code == 200
    saved = continued.json()
    assert saved["title"] == "Hydroxyurea in sickle cell"
    assert saved["ready"] is True
    assert saved["seed"] == "sickle AND hydroxyurea"
    assert [item["content"] for item in saved["messages"][:3]] == [
        "hydroxyurea in sickle cell disease",
        "What should this settle?",
        "Crises in adults.",
    ]

    listed = client.get("/research/chats", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["chats"][0]["chat_id"] == body["chat_id"]
    assert listed.json()["chats"][0]["preview"] == "Hydroxyurea in sickle cell"

    again = client.get(f"/research/chats/{body['chat_id']}", headers=headers)
    assert again.status_code == 200
    assert again.json()["messages"][-1]["role"] == "assistant"


def test_another_account_cannot_open_the_chat(monkeypatch):
    _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        return _json_reply()

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    owner = _open(client, "Grace Hopper", "grace-chat@lab.com")
    other = _open(client, "Mary Jackson", "mary-chat@lab.com")
    started = client.post(
        "/research/chats",
        json={"content": "metformin", "limit": 15},
        headers=owner,
    )
    chat_id = started.json()["chat_id"]
    assert client.get(f"/research/chats/{chat_id}", headers=other).status_code == 404
    hidden = client.post(
        f"/research/chats/{chat_id}",
        json={"content": "Adults only.", "limit": 15},
        headers=other,
    )
    assert hidden.status_code == 404
    assert len(client.get("/research/chats", headers=owner).json()["chats"]) == 1
    assert client.get("/research/chats", headers=other).json()["chats"] == []


def test_a_failed_brief_does_not_save_a_chat(monkeypatch):
    db = _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        raise BriefUnavailableError("The briefing model did not answer.")

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    headers = _open(client, "Katherine Johnson", "katherine-chat@lab.com")
    response = client.post(
        "/research/chats",
        json={"content": "hydroxyurea", "limit": 15},
        headers=headers,
    )
    assert response.status_code == 503
    assert db.chats.rows == []


def test_a_full_conversation_asks_for_a_new_question(monkeypatch):
    db = _use(monkeypatch)
    client = _client()
    headers = _open(client, "Rosalind Franklin", "rosalind-chat@lab.com")
    account_id = db.accounts.rows[0]["_id"]
    db.chats.insert_one(
        {
            "_id": "chat_full",
            "account_id": account_id,
            "title": "Full thread",
            "messages": [
                {"role": "user" if index % 2 == 0 else "assistant", "content": f"turn {index}"}
                for index in range(16)
            ],
            "limit": 15,
            "ready": False,
            "seed": None,
            "notes": [],
            "suggestions": [],
            "source": "script",
            "research_id": None,
            "updated_at": "2026-10-08T00:00:00+00:00",
        }
    )
    response = client.post(
        "/research/chats/chat_full",
        json={"content": "One more.", "limit": 15},
        headers=headers,
    )
    assert response.status_code == 422
    assert "new question" in response.json()["detail"]


def test_a_scripted_chat_is_saved_without_a_model(monkeypatch):
    _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        raise _NoModelError

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    headers = _open(client, "Dorothy Vaughan", "dorothy-chat@lab.com")
    response = client.post(
        "/research/chats",
        json={"content": "hydroxyurea", "limit": 12},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "script"
    assert body["ready"] is False
    assert "12" in body["messages"][1]["content"]


def test_only_an_owned_run_is_attached(monkeypatch):
    db = _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        return _json_reply()

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    headers = _open(client, "Barbara McClintock", "barbara-chat@lab.com")
    started = client.post(
        "/research/chats",
        json={"content": "hydroxyurea", "limit": 15},
        headers=headers,
    )
    chat_id = started.json()["chat_id"]
    account_id = db.accounts.rows[0]["_id"]
    db.usage.insert_one({"_id": "run-owned", "account_id": account_id})
    db.usage.insert_one({"_id": "run-other", "account_id": "acct_someone_else"})
    refused = client.post(
        f"/research/chats/{chat_id}/research",
        json={"research_id": "run-other"},
        headers=headers,
    )
    assert refused.status_code == 404
    assert client.get(f"/research/chats/{chat_id}", headers=headers).json()["research_id"] is None
    attached = client.post(
        f"/research/chats/{chat_id}/research",
        json={"research_id": "run-owned"},
        headers=headers,
    )
    assert attached.status_code == 200
    assert attached.json()["research_id"] == "run-owned"


def test_unsigned_chat_list_is_refused():
    response = TestClient(app()).get("/research/chats")
    assert response.status_code == 401


def test_a_blank_turn_is_refused(monkeypatch):
    _use(monkeypatch)
    client = _client()
    headers = _open(client, "Chien-Shiung Wu", "chien-chat@lab.com")
    response = client.post(
        "/research/chats",
        json={"content": "   ", "limit": 15},
        headers=headers,
    )
    assert response.status_code == 422


def app():
    from eurepraxis_api.main import app as api

    return api
