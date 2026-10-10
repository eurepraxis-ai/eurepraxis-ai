"""Survey solutions the corpus already records for a problem.

A solution that cites no claim from the problem's own papers is discarded.
When those papers record nothing that approaches the problem, the stored
result is "none in this corpus", which is what the hypothesis stage reads.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from eurepraxis_llm import embeddings, provider
from eurepraxis_prompts import SURVEY_SOLUTIONS
from eurepraxis_schemas import EpistemicStatus

from . import vectors
from .extract import parse_response
from .scope import announce, paper_ids, paper_query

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
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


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


async def relevant_claims(db, problem: dict, size: int) -> list[dict]:
    """The claims most relevant to this problem, across the whole corpus.

    Previously this took the first `size` claims belonging to the papers behind
    the problem's finding, which made every problem from one finding see
    identical evidence — the same forty claims whatever was being asked. Any
    difference between the answers then came from the question alone, with the
    evidence held constant, which is not a survey of the literature.

    Falls back to the paper-scoped query when nothing has been embedded, so the
    stage degrades rather than failing.
    """
    statement = problem.get("statement") or ""
    paper_ids = problem.get("paper_ids") or []

    fallback = (
        list(db.claims.find({"paper_id": {"$in": paper_ids}}).limit(size)) if paper_ids else []
    )

    if not statement:
        return fallback

    try:
        vector = (await embeddings().embed([statement]))[0]
        qdrant = vectors.client()
        try:
            hits = await vectors.search(qdrant, vector, size)
        finally:
            await qdrant.close()
    except Exception as e:  # noqa: BLE001 - retrieval must not stop the run
        log.warning("relevance search unavailable, using the problem's papers: %.100s", e)
        return fallback

    if not hits:
        return fallback

    found = list(db.claims.find({"_id": {"$in": [hit["claim_id"] for hit in hits]}}))
    # Restore the order the search returned them in: most relevant first, so a
    # truncated prompt keeps the best evidence rather than an arbitrary slice.
    rank = {hit["claim_id"]: position for position, hit in enumerate(hits)}
    found.sort(key=lambda claim: rank.get(claim["_id"], len(rank)))
    return found


async def run(limit: int | None, resurvey: bool, run_id: str | None = None) -> int:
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
        claims = await relevant_claims(db, problem, CLAIM_LIMIT)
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
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.resurvey, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
