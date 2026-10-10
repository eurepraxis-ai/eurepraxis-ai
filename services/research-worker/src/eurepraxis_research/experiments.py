"""Design an experiment that would test a stored hypothesis.

A design that does not cite the hypothesis it was given is discarded. The
status is a proposal: nothing here has been run.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import DESIGN_EXPERIMENTS
from eurepraxis_schemas import EpistemicStatus

from .extract import parse_response
from .scope import announce, paper_ids, paper_query

log = logging.getLogger("eurepraxis.research")


@dataclass(frozen=True, slots=True)
class ExperimentContext:
    hypothesis: dict


@dataclass(frozen=True, slots=True)
class Experiment:
    design: str
    expected_outcome: str | None
    designed_by: str
    status: str = EpistemicStatus.PROPOSAL.value


def build_prompt(context: ExperimentContext) -> str:
    hypothesis = context.hypothesis
    return DESIGN_EXPERIMENTS.render(
        hypothesis=hypothesis["statement"],
        would_falsify=hypothesis.get("would_falsify") or "(none recorded)",
    )


def verify(raw: dict[str, Any], designed_by: str) -> Experiment | None:
    """Accept a design only when it cites the hypothesis it was shown."""
    design = str(raw.get("design") or "").strip()
    if not design:
        return None

    cited = raw.get("follows_from")
    if not isinstance(cited, list) or 1 not in cited:
        return None

    outcome = raw.get("expected_outcome")
    return Experiment(
        design=design,
        expected_outcome=str(outcome).strip() if outcome else None,
        designed_by=designed_by,
    )


async def design(context: ExperimentContext, llm=None) -> list[Experiment]:
    llm = llm or provider(tier=DESIGN_EXPERIMENTS.tier)
    completion = await llm.complete(
        build_prompt(context),
        tier=DESIGN_EXPERIMENTS.tier,
        max_tokens=4096,
    )
    designed_by = f"{DESIGN_EXPERIMENTS.ref} via {completion.ref}"
    experiments = [
        verify(raw, designed_by) for raw in parse_response(completion.text, key="experiments")
    ]
    return [experiment for experiment in experiments if experiment is not None]


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


async def run(limit: int | None, redesign: bool, run_id: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)

    if ids is None:
        hypotheses = list(db.hypotheses.find({}))
    else:
        problem_ids = [
            problem["_id"]
            for problem in db.problems.find(paper_query(ids, "paper_ids"), {"_id": 1})
        ]
        hypotheses = list(db.hypotheses.find({"problem_id": {"$in": problem_ids}}))
    if not hypotheses:
        if run_id:
            log.info("no hypotheses in this run")
            return 0
        log.error("no hypotheses; run `python -m eurepraxis_research.hypotheses` first")
        return 1

    if not redesign:
        done = set(db.experiments.distinct("hypothesis_id"))
        hypotheses = [hypothesis for hypothesis in hypotheses if hypothesis["_id"] not in done]
    if not hypotheses:
        log.info("every hypothesis has a design; use --redesign to redo")
        return 0
    if limit:
        hypotheses = hypotheses[:limit]

    log.info("designing experiments for %d hypotheses", len(hypotheses))
    stored = 0

    for index, hypothesis in enumerate(hypotheses, start=1):
        try:
            experiments = await design(ExperimentContext(hypothesis=hypothesis))
        except Exception as e:  # noqa: BLE001 - one hypothesis must not stop the run
            log.error("hypothesis %d/%d failed: %.140s", index, len(hypotheses), e)
            continue

        if not experiments:
            log.info("  %d/%d  no design cited the hypothesis", index, len(hypotheses))
            continue

        db.experiments.delete_many({"hypothesis_id": hypothesis["_id"]})
        for order, experiment in enumerate(experiments):
            db.experiments.update_one(
                {"_id": f"{hypothesis['_id']}:experiment:{order}"},
                {
                    "$set": {
                        "hypothesis_id": hypothesis["_id"],
                        "design": experiment.design,
                        "expected_outcome": experiment.expected_outcome,
                        "status": experiment.status,
                        "derived_from": [hypothesis["_id"]],
                        "designed_by": experiment.designed_by,
                        "designed_at": datetime.now(UTC),
                    }
                },
                upsert=True,
            )
            stored += 1
        log.info("  %d/%d  %d designs", index, len(hypotheses), len(experiments))

    log.info("stored %d experiments", stored)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Design experiments for stored hypotheses")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--redesign", action="store_true")
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.redesign, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
