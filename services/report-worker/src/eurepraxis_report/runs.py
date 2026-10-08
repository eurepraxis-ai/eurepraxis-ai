"""Start an investigation and read it back.

The API does not run the pipeline inside the request. It records a run id and
hands the same command the CLI runs to a child process, then reads the run
document that command writes.
"""

from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime
from typing import Any


def new_run_id(now: datetime | None = None) -> str:
    moment = now or datetime.now(UTC)
    return moment.strftime("run-%Y%m%d-%H%M%S")


def command_for(
    question: str,
    limit: int,
    binary: str | None = None,
    run_id: str | None = None,
    resume: bool = False,
) -> list[str]:
    """The argv that runs one investigation.

    `EUREPRAXIS_BIN` selects an already-built binary. Without it, cargo builds
    the CLI the same way the README does. `run_id` is the handle the API
    already returned, so the child writes that run and not a second one.
    """
    tool = binary if binary is not None else os.getenv("EUREPRAXIS_BIN", "")
    if tool:
        argv = [tool, "research", "start", question, "--limit", str(limit)]
    else:
        argv = [
            "cargo",
            "run",
            "-p",
            "eurepraxis-cli",
            "--",
            "research",
            "start",
            question,
            "--limit",
            str(limit),
        ]
    if run_id:
        argv.extend(["--run-id", run_id])
    if resume:
        argv.append("--resume")
    return argv


def spawn(
    question: str,
    limit: int,
    run_id: str | None = None,
    resume: bool = False,
) -> subprocess.Popen[bytes]:
    """Start the investigation and return immediately.

    The child leads its own session, so pause and cancel can signal that
    session without signalling the API process.
    """
    return subprocess.Popen(
        command_for(question, limit, run_id=run_id, resume=resume),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def database():
    from pymongo import MongoClient

    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    name = os.getenv("MONGODB_DATABASE", "eurepraxis")
    return MongoClient(uri, serverSelectionTimeoutMS=1500)[name]


def fetch_run(db, run_id: str) -> dict[str, Any] | None:
    return db.runs.find_one({"_id": run_id})


def fetch_report(db, run_id: str) -> str | None:
    found = db.reports.find_one({"_id": run_id})
    if not found:
        return None
    return found.get("markdown")
