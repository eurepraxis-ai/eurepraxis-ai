"""Saved briefing conversations.

A chat is the thread that settles a question before Europe PMC is searched.
It belongs to one account. Opening it again continues the same thread. Nothing
here searches or spends hosted tokens.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from eurepraxis_api.schemas.research import (
    BriefMessage,
    ChatList,
    ChatOut,
    ChatSummary,
)
from eurepraxis_api.services import brief, live
from eurepraxis_api.services.accounts import clock

MAX_MESSAGES = 16
_LIST_LIMIT = 50


class ChatFullError(Exception):
    """The thread has reached the briefing window."""


async def begin(db, account_id: str, content: str, limit: int) -> ChatOut:
    """Start a chat with the researcher's first message."""
    user = BriefMessage(role="user", content=content)
    reply = await brief.discuss([user], limit, live.workspace_brief(db, account_id))
    now = clock()
    doc = {
        "_id": "chat_" + uuid.uuid4().hex,
        "account_id": account_id,
        "title": reply.title,
        "messages": [_plain(user), {"role": "assistant", "content": reply.reply}],
        "limit": reply.limit,
        "ready": reply.ready,
        "seed": reply.seed,
        "notes": reply.notes,
        "suggestions": reply.suggestions,
        "source": reply.source,
        "research_id": None,
        "created_at": now,
        "updated_at": now,
    }
    db.chats.insert_one(doc)
    return _out(doc)


async def continue_chat(
    db, account_id: str, chat_id: str, content: str, limit: int
) -> ChatOut | None:
    """Append one message. A missing or foreign chat is None."""
    row = _owned(db, account_id, chat_id)
    if row is None:
        return None
    history = _messages(row.get("messages"))
    if len(history) >= MAX_MESSAGES:
        raise ChatFullError
    user = BriefMessage(role="user", content=content)
    history.append(user)
    reply = await brief.discuss(history, limit, live.workspace_brief(db, account_id))
    title = reply.title or _optional_text(row.get("title"))
    updated = {
        "title": title,
        "messages": [_plain(message) for message in history]
        + [{"role": "assistant", "content": reply.reply}],
        "limit": reply.limit,
        "ready": reply.ready,
        "seed": reply.seed,
        "notes": reply.notes,
        "suggestions": reply.suggestions,
        "source": reply.source,
        "updated_at": clock(),
    }
    db.chats.update_one({"_id": chat_id, "account_id": account_id}, {"$set": updated})
    row.update(updated)
    return _out(row)


def list_chats(db, account_id: str) -> ChatList:
    """This account's briefings, most recently used first."""
    rows = list(db.chats.find({"account_id": account_id}))
    rows.sort(key=lambda row: _iso(row.get("updated_at")), reverse=True)
    items = [
        _summary(row)
        for row in rows[:_LIST_LIMIT]
        if isinstance(row.get("_id"), str)
    ]
    return ChatList(chats=items)


def read_chat(db, account_id: str, chat_id: str) -> ChatOut | None:
    """One owned briefing. Another account's chat is None."""
    row = _owned(db, account_id, chat_id)
    if row is None:
        return None
    return _out(row)


def attach_run(db, account_id: str, chat_id: str, research_id: str) -> bool:
    """Remember which investigation this briefing started.

    The run must already belong to the same account. A foreign id does not
    attach, and the chat is left unchanged.
    """
    if _owned(db, account_id, chat_id) is None:
        return False
    usage = db.usage.find_one({"_id": research_id})
    if not usage or usage.get("account_id") != account_id:
        return False
    db.chats.update_one(
        {"_id": chat_id, "account_id": account_id},
        {"$set": {"research_id": research_id}},
    )
    return True


def _owned(db, account_id: str, chat_id: str) -> dict[str, Any] | None:
    row = db.chats.find_one({"_id": chat_id})
    if not row or row.get("account_id") != account_id:
        return None
    return row


def _summary(row: dict[str, Any]) -> ChatSummary:
    return ChatSummary(
        chat_id=row["_id"],
        title=_optional_text(row.get("title")),
        preview=_preview(row),
        updated_at=_iso(row.get("updated_at")),
        research_id=_optional_text(row.get("research_id")),
    )


def _out(row: dict[str, Any]) -> ChatOut:
    source = row.get("source")
    if source not in ("model", "script"):
        source = "script"
    limit = row.get("limit")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        limit = 15
    return ChatOut(
        chat_id=row["_id"],
        title=_optional_text(row.get("title")),
        messages=_messages(row.get("messages")),
        limit=limit,
        ready=row.get("ready") is True,
        seed=_optional_text(row.get("seed")),
        notes=_strings(row.get("notes"), 3, 240),
        suggestions=_strings(row.get("suggestions"), 4, 180),
        source=source,
        research_id=_optional_text(row.get("research_id")),
        updated_at=_iso(row.get("updated_at")),
    )


def _preview(row: dict[str, Any]) -> str:
    title = _optional_text(row.get("title"))
    if title:
        return title[:80]
    for message in _messages(row.get("messages")):
        if message.role == "user" and message.content:
            return message.content[:80]
    return "New chat"


def _messages(value: object) -> list[BriefMessage]:
    if not isinstance(value, list):
        return []
    found: list[BriefMessage] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        text = content.strip()
        if not text:
            continue
        found.append(BriefMessage(role=role, content=text[:2000]))
    return found


def _plain(message: BriefMessage) -> dict[str, str]:
    return {"role": message.role, "content": message.content}


def _strings(value: object, count: int, length: int) -> list[str]:
    if not isinstance(value, list):
        return []
    found: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            found.append(item.strip()[:length])
        if len(found) == count:
            break
    return found


def _optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _iso(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if value is None:
        return ""
    return str(value)
