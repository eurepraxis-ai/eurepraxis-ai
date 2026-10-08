"""The side-effecting halves of the workflow.

Everything that touches the store, the network or a model lives here. A
workflow must replay identically from its history, so none of that can run in
workflow code — it runs in activities, whose results Temporal records.

Each stage is run as a subprocess rather than imported. The pipeline is already
a set of command-line workers, the boundary is one the project keeps
elsewhere, and a stage that exhausts memory takes its own process down rather
than the worker polling the queue.
"""

from __future__ import annotations

import asyncio
import os
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path

from temporalio import activity


@dataclass
class StageResult:
    command: str
    returncode: int
    tail: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


@dataclass
class Waiting:
    """What the planner says is outstanding, as plain data the workflow can read."""

    action: str
    command: str
    pending: int
    reason: str
    cost: str


@activity.defn
async def survey_corpus() -> list[Waiting]:
    """Ask the planner what is waiting.

    An activity rather than workflow code because it reads the database, and a
    workflow that read the database could not replay.
    """
    from eurepraxis_research.plan import database, survey
    from eurepraxis_research.planner import actions

    plan = actions(survey(database()))
    return [Waiting(a.name, a.command, a.pending, a.reason, a.cost) for a in plan]


def resolve(argv: list[str]) -> list[str]:
    """Make a planner command runnable from wherever the worker lives.

    The planner names commands as a person would type them. `python` must be
    this environment's interpreter rather than whatever is first on PATH, and
    the Rust CLI is a build artefact that is normally not on PATH at all.
    """
    if not argv:
        return argv

    head, *rest = argv
    root = Path(os.getenv("EUREPRAXIS_ROOT", "."))

    if head == "python":
        return [os.getenv("EUREPRAXIS_PYTHON") or "uv", "run", "python", *rest]

    if head == "eurepraxis" and shutil.which("eurepraxis") is None:
        built = root / "target" / "debug" / "eurepraxis"
        if built.exists():
            return [str(built), *rest]

    return argv


@activity.defn
async def run_stage(command: str) -> StageResult:
    """Run one bounded chunk of a stage.

    Heartbeats while it runs so Temporal can tell a slow stage from a dead
    worker: embedding a large corpus is legitimately slow, and without a
    heartbeat the only way to express that is a timeout long enough to hide a
    crash.
    """
    argv = resolve(shlex.split(command))
    process = await asyncio.create_subprocess_exec(
        *argv,
        cwd=os.getenv("EUREPRAXIS_ROOT", "."),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )

    lines: list[str] = []
    assert process.stdout is not None
    while True:
        try:
            raw = await asyncio.wait_for(process.stdout.readline(), timeout=20)
        except TimeoutError:
            activity.heartbeat("waiting")
            continue
        if not raw:
            break
        line = raw.decode(errors="replace").rstrip()
        lines.append(line)
        activity.heartbeat(line[:120])

    await process.wait()
    return StageResult(
        command=command,
        returncode=process.returncode or 0,
        tail="\n".join(lines[-8:]),
    )
