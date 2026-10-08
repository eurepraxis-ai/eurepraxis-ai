"""Pause, cancel, and resume one investigation.

Pause stops the child process and writes a tar.gz of the run record, its
events, and the usage row. Resume starts the CLI again with --resume when
that record is still there, so finished stages are not repeated. Cancel stops
the process and does not leave the run resumable. Neither call spends hosted
tokens.
"""

from __future__ import annotations

import io
import json
import os
import signal
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eurepraxis_report.runs import spawn

from eurepraxis_api.schemas.research import InvestigationLive
from eurepraxis_api.services import live


class ControlError(Exception):
    """The run cannot be paused, cancelled, or resumed."""

    def __init__(self, status: int, detail: str) -> None:
        self.status = status
        self.detail = detail
        super().__init__(detail)


_SETTLED = {"complete", "failed", "cancelled"}


def snapshot_dir() -> Path:
    return Path(os.getenv("EUREPRAXIS_SNAPSHOT_DIR", "var/snapshots"))


def pause_run(db, account_id: str, research_id: str) -> InvestigationLive:
    """Stop a running investigation and save a snapshot that can resume it."""
    usage = _require(db, account_id, research_id)
    current = live.read_live(db, account_id, research_id)
    if current is None or current.status not in {"running", "accepted"}:
        raise ControlError(409, "This investigation is not running.")
    _stop_process(usage.get("pid"))
    _fold_active_time(db, research_id)
    _write_run(db, research_id, {"status": "paused", "paused_at": _now()})
    path = write_snapshot(db, research_id, snapshot_dir())
    db.usage.update_one(
        {"_id": research_id},
        {
            "$set": {
                "control_status": "paused",
                "resumable": True,
                "snapshot": str(path),
            },
            "$unset": {"pid": ""},
        },
    )
    found = live.read_live(db, account_id, research_id)
    if found is None:
        raise ControlError(404, f"no run {research_id}")
    return found


def cancel_run(db, account_id: str, research_id: str) -> InvestigationLive:
    """Stop an investigation. A cancelled run cannot be resumed."""
    usage = _require(db, account_id, research_id)
    current = live.read_live(db, account_id, research_id)
    if current is None or current.status in _SETTLED:
        raise ControlError(409, "This investigation is already finished.")
    _stop_process(usage.get("pid"))
    _write_run(
        db,
        research_id,
        {"status": "cancelled", "finished_at": _now()},
    )
    db.usage.update_one(
        {"_id": research_id},
        {"$set": {"control_status": "cancelled", "resumable": False}, "$unset": {"pid": ""}},
    )
    found = live.read_live(db, account_id, research_id)
    if found is None:
        raise ControlError(404, f"no run {research_id}")
    return found


def resume_run(db, account_id: str, research_id: str) -> InvestigationLive:
    """Continue a paused investigation from the stages that are not done."""
    usage = _require(db, account_id, research_id)
    current = live.read_live(db, account_id, research_id)
    if current is None or not current.resumable:
        raise ControlError(409, "This investigation cannot be resumed.")
    path = _snapshot_path(usage)
    if path is None:
        raise ControlError(409, "The saved snapshot is missing.")
    restore_if_missing(db, path, research_id)
    moment = _now()
    _write_run(
        db,
        research_id,
        {"status": "running", "resumed_at": moment},
        unset=("paused_at", "finished_at"),
    )
    db.usage.update_one(
        {"_id": research_id},
        {"$set": {"control_status": "running", "resumable": False}},
    )
    resume = _run(db, research_id) is not None
    try:
        child = spawn(
            str(usage.get("seed") or current.seed),
            int(usage.get("limit") or current.limit),
            research_id,
            resume=resume,
        )
    except Exception as exc:  # noqa: BLE001 - the pause stays in place if the child does not start
        _write_run(db, research_id, {"status": "paused", "paused_at": moment})
        db.usage.update_one(
            {"_id": research_id},
            {"$set": {"control_status": "paused", "resumable": True}},
        )
        raise ControlError(503, "The investigation did not resume.") from exc
    pid = getattr(child, "pid", None)
    if isinstance(pid, int) and pid > 1:
        db.usage.update_one({"_id": research_id}, {"$set": {"pid": pid}})
    found = live.read_live(db, account_id, research_id)
    if found is None:
        raise ControlError(404, f"no run {research_id}")
    return found


def open_snapshot(db, account_id: str, research_id: str) -> Path:
    """The latest tar.gz for this investigation, if it is still on disk."""
    usage = _require(db, account_id, research_id)
    path = _snapshot_path(usage)
    if path is None:
        raise ControlError(404, "No snapshot is saved for this investigation.")
    return path


def write_snapshot(db, research_id: str, directory: Path) -> Path:
    """Write run, events, usage, and report into one gzipped tar."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = _now().strftime("%Y%m%dT%H%M%SZ")
    safe = "".join(char if char.isalnum() or char in "-_" else "-" for char in research_id)[:80]
    path = directory / f"{safe}-{stamp}.tar.gz"
    run = _run(db, research_id) or {}
    done = [
        str(stage.get("name"))
        for stage in list(run.get("stages") or [])
        if stage.get("status") == "done" and stage.get("name")
    ]
    names = [name for name, _label, _work in live.STAGES]
    paused_at = next((name for name in names if name not in done), None)
    manifest = {
        "research_id": research_id,
        "status": "paused",
        "stages_done": done,
        "paused_at_stage": paused_at,
        "saved_at": _now().isoformat(),
        "note": "Stages marked done were finished. The paused stage runs again on resume.",
    }
    report = None
    if _has(db, "reports"):
        report = _collection(db, "reports").find_one({"_id": research_id})
    events: list[Any] = []
    if _has(db, "events"):
        events = list(_collection(db, "events").find({"research_id": research_id}))
    usage = db.usage.find_one({"_id": research_id}) or {}
    files = {
        "manifest.json": manifest,
        "run.json": run,
        "usage.json": {key: value for key, value in usage.items() if key != "pid"},
        "events.json": events,
    }
    if report and report.get("markdown"):
        files["report.json"] = {"markdown": report.get("markdown")}
    with tarfile.open(path, "w:gz") as archive:
        for name, payload in files.items():
            raw = json.dumps(payload, default=_json_default).encode()
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    return path.resolve()


def restore_if_missing(db, path: Path, research_id: str) -> None:
    """Put the run document back when Mongo no longer has it."""
    if _run(db, research_id) is not None:
        return
    with tarfile.open(path, "r:gz") as archive:
        run = _member(archive, "run.json")
        events = _member(archive, "events.json")
        report = _member(archive, "report.json")
    if isinstance(run, dict) and run:
        run["_id"] = research_id
        run["status"] = "paused"
        _collection(db, "runs").insert_one(run)
    if isinstance(events, list) and _has(db, "events"):
        for event in events:
            if isinstance(event, dict):
                event["research_id"] = research_id
                _collection(db, "events").insert_one(event)
    if isinstance(report, dict) and report.get("markdown") and _has(db, "reports"):
        _collection(db, "reports").insert_one(
            {"_id": research_id, "markdown": report["markdown"]}
        )


def _require(db, account_id: str, research_id: str) -> dict[str, Any]:
    usage = db.usage.find_one({"_id": research_id})
    if not usage or usage.get("account_id") != account_id:
        raise ControlError(404, f"no run {research_id}")
    return usage


def _stop_process(pid: object) -> None:
    if not isinstance(pid, int) or pid <= 1:
        return
    try:
        os.killpg(pid, signal.SIGTERM)
        return
    except ProcessLookupError:
        return
    except PermissionError:
        pass
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return


def _fold_active_time(db, research_id: str) -> None:
    """Add the stretch since the last start or resume into active_seconds."""
    run = _run(db, research_id)
    if not run:
        return
    started = _as_datetime(run.get("started_at"))
    if started is None:
        return
    anchor = _as_datetime(run.get("resumed_at")) or started
    stored = run.get("active_seconds")
    previous = float(stored) if isinstance(stored, int | float) else 0.0
    active = previous + max((_now() - anchor).total_seconds(), 0)
    _write_run(db, research_id, {"active_seconds": active})


def _write_run(db, research_id: str, fields: dict[str, Any], unset: tuple[str, ...] = ()) -> None:
    runs = getattr(db, "runs", None)
    if runs is None or runs.find_one({"_id": research_id}) is None:
        return
    update: dict[str, Any] = {"$set": fields}
    if unset:
        update["$unset"] = dict.fromkeys(unset, "")
    runs.update_one({"_id": research_id}, update)


def _snapshot_path(usage: dict[str, Any]) -> Path | None:
    raw = usage.get("snapshot")
    if not isinstance(raw, str) or not raw:
        return None
    root = snapshot_dir().resolve()
    found = Path(raw).resolve()
    if not found.is_file() or not found.is_relative_to(root):
        return None
    return found


def _run(db, research_id: str) -> dict[str, Any] | None:
    if not _has(db, "runs"):
        return None
    return _collection(db, "runs").find_one({"_id": research_id})


def _has(db, name: str) -> bool:
    return getattr(db, name, None) is not None


def _collection(db, name: str):
    return getattr(db, name)


def _member(archive: tarfile.TarFile, name: str) -> Any:
    if name not in archive.getnames():
        return None
    extracted = archive.extractfile(name)
    if extracted is None:
        return None
    return json.loads(extracted.read().decode())


def _json_default(value: object) -> str:
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=UTC)
        return moment.astimezone(UTC).isoformat()
    raise TypeError(f"Cannot store {type(value).__name__} in a snapshot")


def _as_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    return None


def _now() -> datetime:
    return datetime.now(UTC)
