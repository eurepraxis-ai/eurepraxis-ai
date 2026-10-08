"""Survey solutions the corpus already records for a problem.

A solution that cites no claim from the problem's own papers is discarded.
When those papers record nothing that approaches the problem, the stored
result is "none in this corpus", which is what the hypothesis stage reads.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import SURVEY_SOLUTIONS
from eurepraxis_schemas import EpistemicStatus
from pymongo import MongoClient

from .extract import parse_response

log = logging.getLogger("eurepraxis.research")

#: How many claims a single survey prompt is shown. Past this, a citation
#: number would not refer to anything the model was given.
CLAIM_LIMIT = 40


@dataclass(frozen=True, slots=True)
class SolutionContext:
    problem: dict
    claims: list[dict]


@dataclass(frozen=True, slots=True)
class Solution:
    statement: str
    unresolved: str | None
    claim_ids: list[str]
    surveyed_by: str
    in_corpus: bool = True
    status: str = EpistemicStatus.EVIDENCE.value


def build_prompt(context: SolutionContext) -> str:
    claims = "\n".join(
        f"[{index}] {claim['statement']}" for index, claim in enumerate(context.claims, start=1)
    )
    return SURVEY_SOLUTIONS.render(
        problem=context.problem["statement"],
        claims=claims or "(none)",
    )


def verify(raw: dict[str, Any], context: SolutionContext, surveyed_by: str) -> Solution | None:
    """Accept a solution only if it cites a claim that was actually supplied."""
    statement = str(raw.get("solution") or "").strip()
    if not statement:
        return None

    cited = raw.get("follows_from")
    if not isinstance(cited, list) or not cited:
        return None

    claim_ids: list[str] = []
    for number in cited:
        if isinstance(number, int) and 1 <= number <= len(context.claims):
            claim_ids.append(context.claims[number - 1]["_id"])

    if not claim_ids:
        return None

    unresolved = raw.get("unresolved")
    return Solution(
        statement=statement,
        unresolved=str(unresolved).strip() if unresolved else None,
        claim_ids=claim_ids,
        surveyed_by=surveyed_by,
    )


def none_in_corpus(surveyed_by: str) -> Solution:
    """The honest result when the corpus does not approach the problem."""
    return Solution(
        statement="none in this corpus",
        unresolved=None,
        claim_ids=[],
        surveyed_by=surveyed_by,
        in_corpus=False,
        status="NONE",
    )


async def survey(context: SolutionContext, llm=None) -> list[Solution]:
    """Survey the claims for solutions. An empty claim list calls no model."""
    if not context.claims:
        return []

    llm = llm or provider(tier=SURVEY_SOLUTIONS.tier)
    completion = await llm.complete(
        build_prompt(context),
        tier=SURVEY_SOLUTIONS.tier,
        max_tokens=4096,
    )
    surveyed_by = f"{SURVEY_SOLUTIONS.ref} via {completion.ref}"
    solutions = [
        verify(raw, context, surveyed_by)
        for raw in parse_response(completion.text, key="solutions")
    ]
    return [solution for solution in solutions if solution is not None]


def database():
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    return MongoClient(uri)[os.getenv("MONGODB_DATABASE", "eurepraxis")]


def _store(db, problem: dict, solutions: list[Solution], surveyed_by: str) -> int:
    problem_id = problem["_id"]
    db.solutions.delete_many({"problem_id": problem_id})
    written = solutions or [none_in_corpus(surveyed_by)]
    for order, solution in enumerate(written):
        suffix = str(order) if solution.in_corpus else "none"
        db.solutions.update_one(
            {"_id": f"{problem_id}:solution:{suffix}"},
            {
                "$set": {
                    "problem_id": problem_id,
                    "statement": solution.statement,
                    "unresolved": solution.unresolved,
                    "claim_ids": solution.claim_ids,
                    "in_corpus": solution.in_corpus,
                    "status": solution.status,
                    "surveyed_by": solution.surveyed_by,
                    "surveyed_at": datetime.now(UTC),
                }
            },
            upsert=True,
        )
    return len(written)


async def run(limit: int | None, resurvey: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    problems = list(db.problems.find({}))
    if not problems:
        log.error("no problems; run `python -m eurepraxis_research.formulate` first")
        return 1

    if not resurvey:
        done = set(db.solutions.distinct("problem_id"))
        problems = [problem for problem in problems if problem["_id"] not in done]
    if not problems:
        log.info("every problem has been surveyed; use --resurvey to redo")
        return 0
    if limit:
        problems = problems[:limit]

    log.info("surveying solutions for %d problems", len(problems))
    stored = 0

    for index, problem in enumerate(problems, start=1):
        paper_ids = problem.get("paper_ids") or []
        claims = (
            list(db.claims.find({"paper_id": {"$in": paper_ids}}).limit(CLAIM_LIMIT))
            if paper_ids
            else []
        )
        context = SolutionContext(problem=problem, claims=claims)
        try:
            solutions = await survey(context)
        except Exception as e:  # noqa: BLE001 - one problem must not stop the run
            log.error("problem %d/%d failed: %.140s", index, len(problems), e)
            continue

        surveyed_by = solutions[0].surveyed_by if solutions else f"{SURVEY_SOLUTIONS.ref}"
        count = _store(db, problem, solutions, surveyed_by)
        stored += count
        log.info(
            "  %d/%d  %d solutions from %d claims",
            index,
            len(problems),
            count if solutions else 0,
            len(claims),
        )

    log.info("stored %d solution records", stored)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Survey solutions already in the corpus")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resurvey", action="store_true")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.resurvey))


if __name__ == "__main__":
    sys.exit(main())
