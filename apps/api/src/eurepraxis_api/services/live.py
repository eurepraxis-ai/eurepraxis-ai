"""What the workspace shows while an investigation runs.

The numbers are a plan, not a measurement of a finished cluster. Ingest, parse,
and extract grow with the paper limit. Each later stage is a flat pass. After
half a minute of recorded work, the remainder bends toward the pace already
seen, and that bend is clamped so one fast stage cannot pretend the rest of
the pipeline is free.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import eurepraxis_bus as bus
from starlette.requests import Request

from eurepraxis_api.schemas.research import (
    EstimateOut,
    EventOut,
    InvestigationList,
    InvestigationLive,
    InvestigationSummary,
    StageOut,
)

# Minutes. Corpus stages scale with the requested paper limit.
CORPUS_MINUTES_PER_PAPER = 1.5
JUDGEMENT_MINUTES = 2.0
# The clock is ignored until a stage has actually had time to run.
CLOCK_AFTER_MINUTES = 0.5
PACE_MIN = 0.5
PACE_MAX = 3.0

STAGES: tuple[tuple[str, str, str], ...] = (
    ("ingest", "Ingest", "Search Europe PMC and store open-access papers"),
    ("parse", "Parse", "Read the full text into passages"),
    ("extract", "Extract", "Check claims against those passages"),
    ("methods", "Methods", "Read the methods"),
    ("embed", "Embed", "Compare claims"),
    ("relate", "Relate", "Record disagreements"),
    ("synthesise", "Synthesise", "Write findings"),
    ("limitations", "Limitations", "Read the limits the papers state"),
    ("gaps", "Gaps", "Mark gaps grounded in those limits"),
    ("problems", "Problems", "State a problem from each gap"),
    ("solutions", "Solutions", "Look for an answer already in the corpus"),
    ("hypotheses", "Hypotheses", "Write a hypothesis and what would falsify it"),
    ("experiments", "Experiments", "Propose an experiment"),
    ("report", "Report", "Project the stored record into a report"),
)

CORPUS = {"ingest", "parse", "extract"}
STAGE_NAMES = {name for name, _label, _work in STAGES}
_LIST_LIMIT = 40


def stage_minutes(name: str, limit: int) -> float:
    if name in CORPUS:
        return CORPUS_MINUTES_PER_PAPER * limit
    return JUDGEMENT_MINUTES


def prior_total(limit: int) -> float:
    return sum(stage_minutes(name, limit) for name, _label, _work in STAGES)


def remaining_minutes(
    limit: int,
    done: set[str],
    elapsed_minutes: float | None,
) -> tuple[int, int]:
    """Low and high minutes still expected, as whole minutes."""
    known = {name for name in done if name in STAGE_NAMES}
    spent = sum(stage_minutes(name, limit) for name in known)
    total = prior_total(limit)
    left = max(total - spent, 0)
    if (
        elapsed_minutes is not None
        and elapsed_minutes >= CLOCK_AFTER_MINUTES
        and spent > 0
        and total > 0
    ):
        weight = min(spent / total, 1)
        pace = min(PACE_MAX, max(PACE_MIN, elapsed_minutes / spent))
        left = left * ((1 - weight) + weight * pace)
    low = max(1, round(left * 0.8))
    high = max(low, round(left * 1.25))
    return low, high


def format_span(low: int, high: int) -> str:
    def unit(minutes: int) -> str:
        if minutes == 1:
            return "1 minute"
        return f"{minutes} minutes"

    if low == high:
        return unit(low)
    return f"{low}–{high} minutes"


def estimate_for(
    limit: int,
    done: set[str],
    elapsed_minutes: float | None,
    status: str,
) -> EstimateOut:
    low, high = remaining_minutes(limit, done, elapsed_minutes)
    if status == "complete":
        label = "Finished"
    elif status == "failed":
        label = "Stopped"
    elif status == "cancelled":
        label = "Cancelled"
    else:
        label = f"About {format_span(low, high)} left"
    return EstimateOut(
        low_minutes=low,
        high_minutes=high,
        label=label,
        stages_done=len(done),
        stages_total=len(STAGES),
    )


def _reachable(db, account_id: str) -> dict[str, Any]:
    """A query matching every run this account is allowed to read.

    A run belongs to the workspace that paid for it, so every member of that
    workspace can read it: a shared pool whose runs stayed private would be a
    shared bill and nothing else. The account clause keeps runs charged before
    workspaces existed reachable by whoever started them.
    """
    rows = list(db.memberships.find({"account_id": account_id}))
    ids = [row["workspace_id"] for row in rows]
    return {
        "$or": [
            {"workspace_id": {"$in": ids}},
            # Charged before workspaces existed, so there is no membership to
            # check. The clause is narrowed to those rows deliberately: left
            # open, it would keep a removed member reading the runs they
            # started, and removal would revoke nothing that matters.
            {"workspace_id": None, "account_id": account_id},
        ]
    }


def list_investigations(db, account_id: str, now: datetime | None = None) -> InvestigationList:
    moment = now or datetime.now(UTC)
    rows = list(db.usage.find(_reachable(db, account_id)))
    rows.sort(key=lambda row: _stamp(row.get("created_at")), reverse=True)
    items = [
        _summary(db, row, moment) for row in rows[:_LIST_LIMIT] if isinstance(row.get("_id"), str)
    ]
    return InvestigationList(investigations=items)


def read_live(
    db,
    account_id: str,
    research_id: str,
    now: datetime | None = None,
) -> InvestigationLive | None:
    usage = _owned(db, account_id, research_id)
    if usage is None:
        return None
    return _live(db, usage, now or datetime.now(UTC))


def workspace_brief(db, account_id: str, now: datetime | None = None) -> str:
    """Account totals the briefing and the stage answers can quote."""
    items = list_investigations(db, account_id, now).investigations
    done = sum(item.status == "complete" for item in items)
    running = sum(item.status in {"running", "accepted"} for item in items)
    failed = sum(item.status == "failed" for item in items)
    cancelled = sum(item.status == "cancelled" for item in items)
    paused = [item for item in items if item.status == "paused"]
    stages_done = sum(item.estimate.stages_done for item in items)
    lines = [
        (
            f"Workspace: {len(items)} investigations, {done} finished, {running} running, "
            f"{len(paused)} paused, {failed} failed, {cancelled} cancelled."
        ),
        f"Stages recorded done across those investigations: {stages_done}.",
    ]
    if not paused:
        lines.append("Can resume: none.")
        return "\n".join(lines)
    lines.append("Can resume:")
    for item in paused:
        found = read_live(db, account_id, item.research_id, now)
        where = "the start"
        if found is not None:
            current = next(
                (stage.label for stage in found.stages if stage.status == "paused"),
                None,
            )
            finished = [stage.label for stage in found.stages if stage.status == "done"]
            where = current or (f"after {finished[-1]}" if finished else "the start")
        lines.append(
            f"- {item.research_id} “{item.seed}” paused at {where}, "
            f"{item.estimate.stages_done} of {item.estimate.stages_total} stages, "
            f"{item.estimate.label}."
        )
    return "\n".join(lines)


def progress_brief(found: InvestigationLive) -> str:
    """How far this investigation has gone, and the clock that is left."""
    current = next(
        (stage for stage in found.stages if stage.status in {"running", "paused"}),
        None,
    )
    lines = [
        f"This investigation is {found.status}.",
        (
            f"{found.estimate.stages_done} of {found.estimate.stages_total} stages are done. "
            f"{found.estimate.label}."
        ),
        f"Papers stored: {found.papers}. Tokens drawn: {found.tokens_charged}.",
        f"Report ready: {'yes' if found.report_ready else 'no'}.",
        f"Snapshot saved: {'yes' if found.snapshot else 'no'}.",
        f"Can resume: {'yes' if found.resumable else 'no'}.",
    ]
    if found.elapsed_minutes is not None:
        unit = "minute" if found.elapsed_minutes == 1 else "minutes"
        lines.append(f"Working time so far: {found.elapsed_minutes} {unit}.")
    if current is not None:
        lines.append(f"Current stage: {current.label} ({current.status}). {current.work}")
    lines.append("Stages:")
    for stage in found.stages:
        note = f" — {stage.detail}" if stage.detail else ""
        lines.append(f"- {stage.label}: {stage.status}{note}")
    return "\n".join(lines)


_POLL_SECONDS = 2.0


async def event_stream(
    db,
    account_id: str,
    research_id: str,
    request: Request,
) -> AsyncIterator[str]:
    """Full snapshots, so a reconnect does not need the events it missed."""
    previous: str | None = None
    quiet = 0
    while True:
        if await request.is_disconnected():
            return
        live = read_live(db, account_id, research_id)
        if live is None:
            return
        payload = json.dumps(live.model_dump(mode="json"), separators=(",", ":"))
        if payload != previous:
            yield f"event: research\ndata: {payload}\n\n"
            previous = payload
            quiet = 0
        else:
            quiet += 1
            if quiet % 8 == 0:
                yield ": keepalive\n\n"
        if live.status in {"complete", "failed", "cancelled"}:
            return
        # Woken by the event bus when there is one, and on the timeout when
        # there is not. Either way the next pass re-reads the whole run from
        # MongoDB: the message is the prompt to look, never the data itself,
        # so a dropped or duplicated notification costs latency and nothing
        # else.
        await bus.wait(research_id, timeout=_POLL_SECONDS)


def _summary(db, usage: dict[str, Any], now: datetime) -> InvestigationSummary:
    research_id = str(usage["_id"])
    run = _run(db, research_id)
    done, status = _progress(run, usage)
    limit = int(usage.get("limit") or 1)
    return InvestigationSummary(
        research_id=research_id,
        seed=_seed(usage, run),
        status=status,
        limit=limit,
        created_at=_iso(usage.get("created_at")),
        estimate=estimate_for(limit, done, _elapsed(run, now, status), status),
    )


def _live(db, usage: dict[str, Any], now: datetime) -> InvestigationLive:
    research_id = str(usage["_id"])
    run = _run(db, research_id)
    recorded = list((run or {}).get("stages") or [])
    done, status = _progress(run, usage)
    limit = int(usage.get("limit") or 1)
    summary = InvestigationSummary(
        research_id=research_id,
        seed=_seed(usage, run),
        status=status,
        limit=limit,
        created_at=_iso(usage.get("created_at")),
        estimate=estimate_for(limit, done, _elapsed(run, now, status), status),
    )
    return InvestigationLive(
        **summary.model_dump(),
        tokens_charged=int(usage.get("tokens") or 0),
        papers=len((run or {}).get("paper_ids") or []),
        stages=_stages(recorded, status),
        events=_events(db, research_id, recorded),
        report_ready=_report_ready(db, research_id),
        snapshot=bool(usage.get("snapshot")),
        resumable=usage.get("resumable") is True and status == "paused",
        elapsed_minutes=_whole_minutes(_elapsed(run, now, status)),
    )


def _progress(
    run: dict[str, Any] | None,
    usage: dict[str, Any] | None = None,
) -> tuple[set[str], str]:
    recorded = list((run or {}).get("stages") or [])
    done = {
        str(stage.get("name"))
        for stage in recorded
        if stage.get("status") == "done" and stage.get("name") in STAGE_NAMES
    }
    overlay = str((usage or {}).get("control_status") or "")
    if overlay == "cancelled":
        return done, "cancelled"
    if any(stage.get("status") == "failed" for stage in recorded):
        return done, "failed"
    if run is None:
        if overlay == "paused":
            return done, "paused"
        return done, "accepted"
    status = str(run.get("status") or "running")
    if status in {"complete", "failed"}:
        return done, status
    if overlay == "paused" or status == "paused":
        return done, "paused"
    if status not in {"running", "complete", "failed", "paused", "cancelled"}:
        status = "running"
    return done, status


def _stages(recorded: list[dict[str, Any]], status: str) -> list[StageOut]:
    by_name = {str(stage.get("name")): stage for stage in recorded if stage.get("name")}
    views: list[StageOut] = []
    marked_running = False
    for name, label, work in STAGES:
        found = by_name.get(name) or {}
        raw = str(found.get("status") or "")
        if raw == "failed":
            state = "failed"
        elif raw == "done":
            state = "done"
        elif status == "paused" and not marked_running:
            state = "paused"
            marked_running = True
        elif status == "running" and not marked_running:
            state = "running"
            marked_running = True
        else:
            state = "waiting"
        detail = found.get("detail")
        views.append(
            StageOut(
                name=name,
                label=label,
                work=work,
                status=state,
                detail=detail if isinstance(detail, str) and detail else None,
            )
        )
    return views


def _events(db, research_id: str, recorded: list[dict[str, Any]]) -> list[EventOut]:
    rows = _collection_rows(db, "events", {"research_id": research_id})
    rows.sort(key=lambda row: _stamp(row.get("timestamp")))
    if rows:
        return [_event_out(row) for row in rows]
    return [_event_out(stage) for stage in recorded if stage.get("name")]


def _event_out(row: dict[str, Any]) -> EventOut:
    stage = row.get("stage") or row.get("name")
    stage_name = stage if isinstance(stage, str) else None
    status = row.get("status") if isinstance(row.get("status"), str) else None
    detail = row.get("detail") if isinstance(row.get("detail"), str) else None
    event = row.get("event") if isinstance(row.get("event"), str) else "StageCompleted"
    return EventOut(
        event=event,
        stage=stage_name,
        status=status,
        detail=detail or None,
        timestamp=_iso(row.get("timestamp") or row.get("at")),
        sentence=_sentence(stage_name, status, detail),
    )


def _sentence(stage: str | None, status: str | None, detail: str | None) -> str:
    label = next((item[1] for item in STAGES if item[0] == stage), stage or "Stage")
    if status == "done":
        base = f"{label} finished"
    elif status == "failed":
        base = f"{label} stopped"
    elif status:
        base = f"{label} reported {status}"
    else:
        base = f"{label} reported"
    if detail:
        return f"{base}. {detail}"
    return f"{base}."


def _owned(db, account_id: str, research_id: str) -> dict[str, Any] | None:
    usage = db.usage.find_one({"_id": research_id})
    if not usage:
        return None
    workspace_id = usage.get("workspace_id")
    if workspace_id:
        shared = db.memberships.find_one({"workspace_id": workspace_id, "account_id": account_id})
        return usage if shared is not None else None
    # Charged before workspaces existed: only the account that paid can read it.
    return usage if usage.get("account_id") == account_id else None


def _run(db, research_id: str) -> dict[str, Any] | None:
    runs = getattr(db, "runs", None)
    if runs is None:
        return None
    return runs.find_one({"_id": research_id})


def _report_ready(db, research_id: str) -> bool:
    reports = getattr(db, "reports", None)
    if reports is None:
        return False
    found = reports.find_one({"_id": research_id})
    return bool(found and found.get("markdown"))


def _collection_rows(db, name: str, query: dict) -> list[dict]:
    collection = getattr(db, name, None)
    if collection is None:
        return []
    return list(collection.find(query))


def _seed(usage: dict[str, Any], run: dict[str, Any] | None) -> str:
    seed = usage.get("seed") or (run or {}).get("question") or ""
    if isinstance(seed, str) and seed.strip():
        return seed.strip()
    return "Untitled investigation"


def _elapsed(run: dict[str, Any] | None, now: datetime, status: str = "running") -> float | None:
    """Minutes the pipeline has actually been working, not time spent paused."""
    if not run:
        return None
    started = _as_datetime(run.get("started_at"))
    if started is None:
        return None
    stored = run.get("active_seconds")
    active = float(stored) if isinstance(stored, int | float) else 0.0
    if status == "paused":
        return max(active, 0) / 60
    if status in {"complete", "failed", "cancelled"}:
        end = _as_datetime(run.get("finished_at")) or now
    else:
        end = now
    anchor = _as_datetime(run.get("resumed_at")) or started
    return max(active + (end - anchor).total_seconds(), 0) / 60


def _whole_minutes(minutes: float | None) -> int | None:
    if minutes is None:
        return None
    return max(0, round(minutes))


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    return None


def _iso(value: Any) -> str | None:
    parsed = _as_datetime(value)
    if parsed is not None:
        return parsed.isoformat()
    if value is None:
        return None
    return str(value)


def _stamp(value: Any) -> str:
    return _iso(value) or ""
