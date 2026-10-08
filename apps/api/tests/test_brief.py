"""The briefing chat that settles a question before a search starts."""

from __future__ import annotations

from eurepraxis_api.schemas.research import BriefMessage
from eurepraxis_api.services.brief import (
    BriefUnavailableError,
    parse_reply,
    scripted,
    suggest_topics,
)
from fastapi.testclient import TestClient
from test_accounts import _client, _use
from test_live import _open


def _question(text: str = "sickle cell disease AND hydroxyurea") -> dict:
    return {"messages": [{"role": "user", "content": text}], "limit": 15}


def test_a_first_scripted_turn_asks_and_does_not_search():
    reply = scripted([BriefMessage(role="user", content="hydroxyurea")], 15)
    assert reply.ready is False
    assert reply.seed is None
    assert reply.title is None
    assert len(reply.suggestions) == 3
    assert reply.source == "script"
    assert "15" in reply.reply


def test_a_scripted_confirmation_keeps_the_question():
    reply = scripted(
        [
            BriefMessage(role="user", content="hydroxyurea in sickle cell disease"),
            BriefMessage(role="assistant", content="What should it settle?"),
            BriefMessage(role="user", content="Yes, search that."),
        ],
        15,
    )
    assert reply.ready is True
    assert reply.seed == "hydroxyurea in sickle cell disease"
    assert reply.title == "hydroxyurea in sickle cell disease"
    assert reply.notes == ["The search uses the question as written."]


def test_a_hedged_reply_does_not_confirm():
    reply = scripted(
        [
            BriefMessage(role="user", content="hydroxyurea"),
            BriefMessage(role="assistant", content="What should it settle?"),
            BriefMessage(role="user", content="Yes, but only adults."),
        ],
        15,
    )
    assert reply.ready is False


def test_prose_from_the_model_is_not_ready():
    reply = parse_reply("I would look at randomised trials.", 15)
    assert reply.ready is False
    assert reply.source == "model"
    assert "randomised" in reply.reply


def test_model_json_can_propose_a_query():
    reply = parse_reply(
        '{"reply":"Search that.","ready":true,"seed":"sickle AND hydroxyurea",'
        '"limit":12,"notes":["Open access only."]}',
        15,
    )
    assert reply.ready is True
    assert reply.seed == "sickle AND hydroxyurea"
    assert reply.limit == 12
    assert reply.notes == ["Open access only."]


def test_model_json_can_name_the_chat():
    reply = parse_reply(
        '{"reply":"That is specific enough.","ready":true,'
        '"seed":"sickle AND hydroxyurea","limit":15,"notes":[],'
        '"title":"Hydroxyurea in sickle cell",'
        '"suggestions":["Does it reduce crises in children?","  ","What limits the trials?"]}',
        15,
    )
    assert reply.title == "Hydroxyurea in sickle cell"
    assert reply.suggestions == [
        "Does it reduce crises in children?",
        "What limits the trials?",
    ]


def test_ready_without_a_query_stays_closed():
    reply = parse_reply('{"reply":"Almost.","ready":true,"seed":null,"limit":15}', 15)
    assert reply.ready is False
    assert reply.seed is None


def test_an_unsigned_brief_is_refused():
    response = TestClient(app()).post("/research/brief", json=_question())
    assert response.status_code == 401


def test_a_blank_message_is_refused(monkeypatch):
    _use(monkeypatch)
    client = _client()
    headers = _open(client, "Ada Lovelace", "ada-brief@lab.com")
    response = client.post(
        "/research/brief",
        json={"messages": [{"role": "user", "content": "   "}], "limit": 15},
        headers=headers,
    )
    assert response.status_code == 422


def test_a_model_reply_is_returned_and_does_not_start_a_run(monkeypatch):
    db = _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        assert limit == 15
        assert messages[0].content == "sickle cell disease AND hydroxyurea"
        return (
            '{"reply":"Should this stay with vaso-occlusive crises?",'
            '"ready":false,"seed":null,"limit":15,"notes":[]}'
        )

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    headers = _open(client, "Grace Hopper", "grace-brief@lab.com")
    response = client.post("/research/brief", json=_question(), headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "model"
    assert body["ready"] is False
    assert "vaso-occlusive" in body["reply"]
    assert db.runs.rows == []
    assert db.usage.rows == []


def test_a_failed_model_is_503(monkeypatch):
    _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        raise BriefUnavailableError("The briefing model did not answer.")

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    headers = _open(client, "Mary Jackson", "mary-brief@lab.com")
    response = client.post("/research/brief", json=_question(), headers=headers)
    assert response.status_code == 503


def test_briefing_stops_after_the_window(monkeypatch):
    _use(monkeypatch)

    async def fake(messages, limit, workspace=""):
        return '{"reply":"What should it settle?","ready":false,"seed":null,"limit":15,"notes":[]}'

    monkeypatch.setattr("eurepraxis_api.services.brief._model", fake)
    client = _client()
    headers = _open(client, "Katherine Johnson", "katherine-brief@lab.com")
    for _ in range(20):
        allowed = client.post("/research/brief", json=_question(), headers=headers)
        assert allowed.status_code == 200
    refused = client.post("/research/brief", json=_question(), headers=headers)
    assert refused.status_code == 429


async def test_suggestions_fall_back_without_a_model(monkeypatch):
    async def missing(prompt, system, max_tokens=400):
        raise BriefUnavailableError("The briefing model did not answer.")

    monkeypatch.setattr("eurepraxis_api.services.brief._complete", missing)
    reply = await suggest_topics()
    assert reply.source == "script"
    assert len(reply.suggestions) == 4


async def test_suggestions_come_from_the_model(monkeypatch):
    _use(monkeypatch)

    async def fake(prompt, system, max_tokens=400):
        return (
            '{"suggestions":["Does aspirin prevent preeclampsia?",'
            '"How does sleep apnea affect blood pressure?",'
            '"What predicts hospital readmission after heart failure?"]}'
        )

    monkeypatch.setattr("eurepraxis_api.services.brief._complete", fake)
    client = _client()
    headers = _open(client, "Rosalind Franklin", "rosalind-suggest@lab.com")
    response = client.get("/research/suggestions", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "model"
    assert "preeclampsia" in body["suggestions"][0]


def test_unsigned_suggestions_are_refused():
    response = TestClient(app()).get("/research/suggestions")
    assert response.status_code == 401


def app():
    from eurepraxis_api.main import app as api

    return api
