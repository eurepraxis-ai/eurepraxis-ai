"""Propose falsifiable hypotheses for a problem.

A hypothesis must cite the problem it was given, name the observation that
would falsify it, and must not copy the finding that problem already rests on.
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
from eurepraxis_prompts import GENERATE_HYPOTHESES
from eurepraxis_schemas import EpistemicStatus

from .extract import parse_response
from .scope import announce, paper_ids, paper_query

log = logging.getLogger("eurepraxis.research")


def _normalise(text: str) -> str:
    return " ".join(text.split()).casefold()


@dataclass(frozen=True, slots=True)
class HypothesisContext:
    problem: dict
    solutions: list[dict]
    finding_statement: str | None


@dataclass(frozen=True, slots=True)
class Hypothesis:
    statement: str
    would_falsify: str
    testable: bool
    hypothesised_by: str
    status: str = EpistemicStatus.HYPOTHESIS.value


def build_prompt(context: HypothesisContext) -> str:
    none_in_corpus = all(not solution.get("in_corpus", True) for solution in context.solutions)
    if not context.solutions or none_in_corpus:
        existing = "none in this corpus"
    else:
        lines = []
        for solution in context.solutions:
            if not solution.get("in_corpus", True):
                continue
            line = f"- {solution['statement']}"
            if solution.get("unresolved"):
                line += f" (unresolved: {solution['unresolved']})"
            lines.append(line)
        existing = "\n".join(lines) or "none in this corpus"

    return GENERATE_HYPOTHESES.render(
        finding=context.finding_statement or "(none recorded)",
        problem=context.problem["statement"],
        existing_solutions=existing,
    )


def verify(
    raw: dict[str, Any], context: HypothesisContext, hypothesised_by: str
) -> Hypothesis | None:
    """Accept a hypothesis only when it cites the problem and can be falsified."""
    statement = str(raw.get("hypothesis") or "").strip()
    if not statement:
        return None

    cited = raw.get("follows_from")
    if not isinstance(cited, list) or 1 not in cited:
        return None

    would_falsify = str(raw.get("would_falsify") or "").strip()
    if not would_falsify:
        return None

    if raw.get("testable") is False:
        return None

    finding = context.finding_statement
    if finding and _normalise(statement) == _normalise(finding):
        return None

    return Hypothesis(
        statement=statement,
        would_falsify=would_falsify,
        testable=True,
        hypothesised_by=hypothesised_by,
    )


async def generate(context: HypothesisContext, llm=None) -> list[Hypothesis]:
    llm = llm or provider(tier=GENERATE_HYPOTHESES.tier)
    completion = await llm.complete(
        build_prompt(context),
        tier=GENERATE_HYPOTHESES.tier,
        max_tokens=4096,
    )
    hypothesised_by = f"{GENERATE_HYPOTHESES.ref} via {completion.ref}"
    hypotheses = [
        verify(raw, context, hypothesised_by)
        for raw in parse_response(completion.text, key="hypotheses")
    ]
    return [hypothesis for hypothesis in hypotheses if hypothesis is not None]


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


async def run(limit: int | None, regenerate: bool, run_id: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)

    problems = list(db.problems.find(paper_query(ids, "paper_ids")))
    if not problems:
        if run_id:
            log.info("no problems in this run")
            return 0
        log.error("no problems; run `python -m eurepraxis_research.formulate` first")
        return 1

    surveyed = set(db.solutions.distinct("problem_id"))
    problems = [problem for problem in problems if problem["_id"] in surveyed]
    if not problems:
        if run_id:
            log.info("no surveyed problems in this run")
            return 0
        log.error("no surveyed problems; run `python -m eurepraxis_research.solutions` first")
        return 1

    if not regenerate:
        done = set(db.hypotheses.distinct("problem_id"))
        problems = [problem for problem in problems if problem["_id"] not in done]
    if not problems:
        log.info("every surveyed problem has hypotheses; use --regenerate to redo")
        return 0
    if limit:
        problems = problems[:limit]

    wanted = [problem["finding_id"] for problem in problems if problem.get("finding_id")]
    findings = {}
    if wanted:
        findings = {
            finding["_id"]: finding for finding in db.findings.find({"_id": {"$in": wanted}})
        }
    log.info("proposing hypotheses for %d problems", len(problems))
    stored = 0

    for index, problem in enumerate(problems, start=1):
        solutions = list(db.solutions.find({"problem_id": problem["_id"]}))
        finding = findings.get(problem.get("finding_id"))
        context = HypothesisContext(
            problem=problem,
            solutions=solutions,
            finding_statement=finding.get("statement") if finding else None,
        )
        try:
            hypotheses = await generate(context)
        except Exception as e:  # noqa: BLE001 - one problem must not stop the run
            log.error("problem %d/%d failed: %.140s", index, len(problems), e)
            continue

        if not hypotheses:
            log.info("  %d/%d  no falsifiable hypothesis", index, len(problems))
            continue

        db.hypotheses.delete_many({"problem_id": problem["_id"]})
        for order, hypothesis in enumerate(hypotheses):
            db.hypotheses.update_one(
                {"_id": f"{problem['_id']}:hypothesis:{order}"},
                {
                    "$set": {
                        "problem_id": problem["_id"],
                        "statement": hypothesis.statement,
                        "would_falsify": hypothesis.would_falsify,
                        "testable": hypothesis.testable,
                        "status": hypothesis.status,
                        "derived_from": [problem["_id"]],
                        "hypothesised_by": hypothesis.hypothesised_by,
                        "hypothesised_at": datetime.now(UTC),
                    }
                },
                upsert=True,
            )
            stored += 1
        log.info("  %d/%d  %d hypotheses", index, len(problems), len(hypotheses))

    log.info("stored %d hypotheses", stored)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Propose falsifiable hypotheses")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--regenerate", action="store_true")
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.regenerate, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
