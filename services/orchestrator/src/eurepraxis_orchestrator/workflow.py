"""The investigation workflow.

A run is a loop: ask what is waiting, do the largest piece of it, ask again.
Temporal records each answer, so a worker that dies mid-corpus resumes at the
next stage rather than at the beginning — which is the failure this exists to
fix, after an embedding job lost twenty thousand claims of progress to a killed
process.

Retrying a stage is safe because the workers are idempotent by construction:
each marks what it has done (`indexed_at`, `embedded_at`, `extracted_at`) and
skips it next time. A retry resumes; it does not redo.

Workflow code must replay identically from history, so it contains no database
access, no clock and no randomness. All of that is in activities.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from eurepraxis_orchestrator.activities import StageResult, Waiting, run_stage, survey_corpus


@dataclass
class Investigation:
    """What a run is allowed to do before it stops and reports."""

    #: Stages to run before stopping. A bound rather than a budget: the loop is
    #: meant to be resumed deliberately, not left to spend an account.
    max_stages: int = 12
    #: Stages whose cost is metered are skipped when false, so a run can do all
    #: the free work on a corpus without spending anything.
    allow_metered: bool = True


@dataclass
class Progress:
    stages_run: int = 0
    stages_failed: int = 0
    last: str = ""
    stopped_because: str = ""


@workflow.defn
class InvestigationWorkflow:
    def __init__(self) -> None:
        self._progress = Progress()
        self._paused = False
        # Actions that ran without reducing their own backlog. An action that
        # queues twenty-five of thirteen thousand is worth doing once and is
        # not worth doing six times, which is what an unguarded loop does.
        self._exhausted: set[str] = set()

    @workflow.query
    def progress(self) -> Progress:
        """Readable while the run is in flight, not only after it."""
        return self._progress

    @workflow.signal
    def pause(self) -> None:
        """Stop after the stage in flight, without losing what is done."""
        self._paused = True

    @workflow.run
    async def run(self, plan: Investigation) -> Progress:
        policy = RetryPolicy(
            maximum_attempts=3,
            initial_interval=timedelta(seconds=10),
            # Rate limits and model outages are the common failure, and both
            # pass. Backing off further than this only idles the worker.
            maximum_interval=timedelta(minutes=5),
        )

        while self._progress.stages_run < plan.max_stages:
            if self._paused:
                self._progress.stopped_because = "paused"
                return self._progress

            waiting: list[Waiting] = await workflow.execute_activity(
                survey_corpus,
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=policy,
            )

            actionable = [item for item in waiting if plan.allow_metered or item.cost != "metered"]
            if not actionable:
                if not waiting:
                    self._progress.stopped_because = "nothing waiting"
                elif self._exhausted:
                    self._progress.stopped_because = "remaining stages cannot progress further here"
                else:
                    self._progress.stopped_because = "only metered work remains"
                return self._progress

            nxt = actionable[0]
            before = nxt.pending
            self._progress.last = f"{nxt.action} ({nxt.pending:,} waiting)"

            result: StageResult = await workflow.execute_activity(
                run_stage,
                nxt.command,
                # Long because a stage legitimately takes hours; the activity
                # heartbeats, so a dead worker is still noticed in a minute.
                start_to_close_timeout=timedelta(hours=6),
                heartbeat_timeout=timedelta(minutes=2),
                retry_policy=policy,
            )

            self._progress.stages_run += 1

            # Re-survey to see whether the stage actually moved its own queue.
            after = await workflow.execute_activity(
                survey_corpus,
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=policy,
            )
            remaining = next((item.pending for item in after if item.action == nxt.action), 0)
            if remaining >= before:
                # It ran, it succeeded, and nothing moved. Repeating it would
                # spend the whole run on one stage that cannot finish here.
                self._exhausted.add(nxt.action)

            if not result.ok:
                # A failed stage stops the run rather than moving to the next:
                # later stages read what earlier ones produce, and running them
                # on a partial result quietly produces a worse answer than none.
                self._progress.stages_failed += 1
                self._progress.stopped_because = f"{nxt.action} failed"
                return self._progress

        self._progress.stopped_because = "reached the stage limit"
        return self._progress
