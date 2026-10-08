"""Settle a question in conversation before Europe PMC is searched.

The model proposes a query. It does not start the pipeline. When no model is
configured, a short script asks the researcher to confirm the question they
already wrote, so the search still cannot begin on the first submit.
"""

from __future__ import annotations

import json
from typing import Any

from eurepraxis_api.schemas.research import AskOut, BriefMessage, BriefOut, StageOut, SuggestOut

SYSTEM = (
    "You brief a researcher before Eurepraxis searches Europe PMC. "
    "The search has not started, and you cannot start it. "
    "Ask one question at a time about what the investigation should settle, "
    "who or what it covers, and what it should leave out. "
    "Keep the paper count from 1 to 100. A larger count costs more and takes longer. "
    "When the question and the count are clear enough to search, set ready to true "
    "and set seed to a short Europe PMC query, not a paragraph. "
    "Set title to null until the investigation can be named in a few words. "
    "When it can, set title to that short name, at most six words, with no quotation marks. "
    "The prompt may list this workspace's investigations, "
    "including paused ones that can be resumed. "
    "You may mention those. You still cannot start, pause, or cancel a run. "
    "suggestions is three research questions related to this conversation. "
    "Each suggestion is one specific sentence. "
    "Reply with only a JSON object and no markdown: "
    '{"reply":"","ready":false,"seed":null,"limit":15,"notes":[],"title":null,"suggestions":[]}. '
    "reply is one or two sentences the researcher will read. "
    "notes is at most three short assumptions."
)

SUGGEST_SYSTEM = (
    "Suggest four biomedical research questions a scientist could investigate "
    "in the Europe PMC literature. Each question is one specific sentence, "
    "not a topic label. Do not repeat a question. "
    "Reply with only a JSON object and no markdown: "
    '{"suggestions":["","","",""]}'
)

STARTERS = (
    "Does hydroxyurea reduce vaso-occlusive crises in sickle cell disease?",
    "Is metformin better than lifestyle change alone for new type 2 diabetes?",
    "What factors are most associated with cervical cancer progression?",
    "Has malaria incidence risen or fallen across southern Africa?",
)

ASK_SYSTEM = (
    "You answer one question about a single stage of an Eurepraxis investigation. "
    "The investigation is already running, paused, or finished. You cannot start, stop, "
    "pause, resume, or change it, and you cannot search Europe PMC. "
    "Use the stage notes and the progress figures in the prompt. "
    "When asked how far it has gone or how long is left, answer from those figures. "
    "If the stage has not reported, say what it is for and that it has not reported. "
    "Reply with one or two plain sentences and no JSON."
)

_YES = (
    "yes",
    "confirm",
    "go ahead",
    "search that",
    "use that",
    "looks right",
    "that's right",
    "that is right",
    "start",
)
_HOLD = ("but", "change", "except", "not ", "don't", "do not", "wait")


class BriefUnavailableError(Exception):
    """The model is configured, and the call failed."""


class _NoModelError(Exception):
    """No credential is configured for the cheap tier."""


def scripted(messages: list[BriefMessage], limit: int) -> BriefOut:
    """A confirmation when the briefing model cannot be called."""
    users = [message.content.strip() for message in messages if message.role == "user"]
    question = users[0]
    ideas = _related(question)
    if len(users) == 1:
        return BriefOut(
            reply=(
                f"Before anything is searched: what should this settle about “{question}”, "
                f"and is {limit} papers the right depth?"
            ),
            ready=False,
            seed=None,
            limit=limit,
            notes=[],
            title=None,
            suggestions=ideas,
            source="script",
        )
    if _confirms(users[-1]):
        notes = [note for note in users[1:-1] if note][:3]
        return BriefOut(
            reply="The query is set. Start the investigation when you want the search to run.",
            ready=True,
            seed=question,
            limit=limit,
            notes=notes or ["The search uses the question as written."],
            title=_name(question),
            suggestions=ideas,
            source="script",
        )
    return BriefOut(
        reply=(
            f"The question stays “{question}”. Confirm it, or say what the search should leave out."
        ),
        ready=False,
        seed=None,
        limit=limit,
        notes=[],
        title=None,
        suggestions=ideas,
        source="script",
    )


def parse_reply(text: str, fallback_limit: int) -> BriefOut:
    """Read the model's JSON. Prose is a question, never a go-ahead."""
    payload = _json_object(text)
    if payload is None:
        reply = text.strip()[:800] or "What should this investigation settle?"
        return BriefOut(
            reply=reply,
            ready=False,
            seed=None,
            limit=fallback_limit,
            notes=[],
            title=None,
            suggestions=[],
            source="model",
        )
    seed = _seed(payload.get("seed"))
    reply = payload.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        reply = "What should this investigation settle?"
    return BriefOut(
        reply=reply.strip()[:800],
        ready=payload.get("ready") is True and seed is not None,
        seed=seed,
        limit=_limit(payload.get("limit"), fallback_limit),
        notes=_notes(payload.get("notes")),
        title=_title(payload.get("title")),
        suggestions=_suggestions(payload.get("suggestions")),
        source="model",
    )


async def discuss(messages: list[BriefMessage], limit: int, workspace: str = "") -> BriefOut:
    """One briefing turn. A missing model falls back to the script."""
    try:
        text = await _model(messages, limit, workspace)
    except _NoModelError:
        return _mention_resume(scripted(messages, limit), workspace)
    return parse_reply(text, limit)


def scripted_topics() -> list[str]:
    """Questions shown when the suggestion model cannot be called."""
    return list(STARTERS)


async def suggest_topics() -> SuggestOut:
    """Four starter questions. A missing or failed model uses the script."""
    try:
        text = await _complete(
            "Suggest four questions a researcher could start.",
            SUGGEST_SYSTEM,
            max_tokens=500,
        )
    except (_NoModelError, BriefUnavailableError):
        return SuggestOut(suggestions=scripted_topics(), source="script")
    payload = _json_object(text)
    found = _suggestions(None if payload is None else payload.get("suggestions"))
    if len(found) < 3:
        return SuggestOut(suggestions=scripted_topics(), source="script")
    return SuggestOut(suggestions=found, source="model")


def scripted_ask(
    label: str,
    status: str,
    work: str,
    detail: str | None,
    reports: list[str],
    progress: str = "",
) -> str:
    """A stage note when the model cannot be called. It does not change the run."""
    state = {
        "done": "finished",
        "running": "working",
        "failed": "stopped",
        "paused": "paused",
    }.get(status, "waiting")
    if reports:
        reply = f"{label} is {state}. {work} Latest report: {reports[-1]}"
    elif detail:
        reply = f"{label} is {state}. {work} Latest note: {detail}"
    elif state == "waiting":
        reply = f"{label} is waiting. {work} It has not reported yet."
    else:
        reply = f"{label} is {state}. {work}"
    figures = _progress_clause(progress)
    if figures:
        return f"{reply} {figures}"[:800]
    return reply


async def ask_about(
    seed: str,
    stage: StageOut,
    reports: list[str],
    messages: list[BriefMessage],
    workspace: str = "",
    progress: str = "",
) -> AskOut:
    """Answer one question about a stage. A missing model falls back to the notes."""
    try:
        text = await _complete(
            _stage_prompt(seed, stage, reports, messages, workspace, progress),
            ASK_SYSTEM,
        )
    except _NoModelError:
        reply = scripted_ask(stage.label, stage.status, stage.work, stage.detail, reports, progress)
        return AskOut(reply=reply, source="script")
    reply = text.strip()[:800] or scripted_ask(
        stage.label, stage.status, stage.work, stage.detail, reports, progress
    )
    return AskOut(reply=reply, source="model")


def _confirms(text: str) -> bool:
    folded = text.lower()
    if any(word in folded for word in _HOLD):
        return False
    return any(word in folded for word in _YES)


def _json_object(text: str) -> dict[str, Any] | None:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`").removeprefix("json").strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        found = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(found, dict):
        return None
    return found


def _seed(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    return text[:2000]


def _limit(value: object, fallback: int) -> int:
    number: object = value
    if isinstance(number, float) and number.is_integer():
        number = int(number)
    if isinstance(number, bool) or not isinstance(number, int):
        return fallback
    if 1 <= number <= 100:
        return number
    return fallback


def _title(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if len(text) < 3:
        return None
    return text[:60]


def _name(question: str) -> str | None:
    """A chat name once the question is clear enough to keep."""
    text = " ".join(question.split()).strip().rstrip("?.")
    if len(text) < 12 or " " not in text:
        return None
    if len(text) > 48:
        shortened = text[:48].rsplit(" ", 1)[0]
        text = shortened or text[:48]
    return text[:60] or None


def _suggestions(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    found: list[str] = []
    for item in value:
        if isinstance(item, str):
            text = " ".join(item.split())
            if text:
                found.append(text[:180])
        if len(found) == 4:
            break
    return found


def _related(topic: str) -> list[str]:
    subject = " ".join(topic.split()).rstrip("?").strip()
    if len(subject) > 90:
        subject = subject[:90].rsplit(" ", 1)[0] or subject[:90]
    if not subject:
        return scripted_topics()[:3]
    return [
        f"What does the literature report about {subject}?",
        f"Which outcomes change when {subject} is compared with usual care?",
        f"What limits the evidence on {subject}?",
    ]


def _notes(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    notes: list[str] = []
    for item in value:
        if isinstance(item, str):
            text = item.strip()
            if text:
                notes.append(text[:240])
        if len(notes) == 3:
            break
    return notes


def _mention_resume(brief: BriefOut, workspace: str) -> BriefOut:
    note = ""
    for line in workspace.splitlines():
        if line.startswith("- "):
            note = f"You can resume {line[2:].rstrip('.')}."
            break
    if not note:
        return brief
    return brief.model_copy(update={"reply": f"{brief.reply} {note}"[:800]})


def _progress_clause(progress: str) -> str:
    kept = [
        line
        for line in progress.splitlines()
        if line and not line.startswith("- ") and line != "Stages:"
    ]
    return " ".join(kept[:4])[:500]


def _render(messages: list[BriefMessage], limit: int, workspace: str = "") -> str:
    lines = []
    if workspace:
        lines.extend([workspace, ""])
    lines.append(f"Paper count the researcher set: {limit}")
    for message in messages:
        speaker = "Researcher" if message.role == "user" else "Brief"
        lines.append(f"{speaker}: {message.content}")
    lines.append("Reply with the JSON object.")
    return "\n".join(lines)


def _stage_prompt(
    seed: str,
    stage: StageOut,
    reports: list[str],
    messages: list[BriefMessage],
    workspace: str = "",
    progress: str = "",
) -> str:
    lines = []
    if workspace:
        lines.extend([workspace, ""])
    if progress:
        lines.extend([progress, ""])
    lines.extend(
        [
            f"Investigation: {seed}",
            f"Stage: {stage.label} ({stage.name})",
            f"Status: {stage.status}",
            f"What this stage does: {stage.work}",
        ]
    )
    if stage.detail:
        lines.append(f"Latest note: {stage.detail}")
    if reports:
        lines.append("Reports:")
        lines.extend(f"- {item}" for item in reports[-6:])
    else:
        lines.append("Reports: none yet.")
    for message in messages:
        speaker = "Researcher" if message.role == "user" else "Answer"
        lines.append(f"{speaker}: {message.content}")
    lines.append("Reply with one or two sentences.")
    return "\n".join(lines)


async def _model(messages: list[BriefMessage], limit: int, workspace: str = "") -> str:
    return await _complete(_render(messages, limit, workspace), SYSTEM, max_tokens=700)


async def _complete(prompt: str, system: str, max_tokens: int = 400) -> str:
    from eurepraxis_llm import ConfigError, MissingCredentialError, provider

    try:
        llm = provider(tier="cheap")
    except (MissingCredentialError, ConfigError) as exc:
        raise _NoModelError from exc
    try:
        result = await llm.complete(prompt, system=system, tier="cheap", max_tokens=max_tokens)
    except Exception as exc:  # noqa: BLE001 - each vendor raises its own errors
        raise BriefUnavailableError("The briefing model did not answer.") from exc
    return result.text
