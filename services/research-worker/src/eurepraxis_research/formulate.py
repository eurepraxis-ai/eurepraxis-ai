"""Run problem formulation over findings that already have gaps."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime

from .problems import ProblemContext, formulate
from .scope import announce, paper_ids, paper_query

log = logging.getLogger("eurepraxis.research")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


async def run(limit: int | None, reformulate: bool, run_id: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)

    findings = list(db.findings.find(paper_query(ids, "paper_ids")))
    if not findings:
        if run_id:
            log.info("no findings in this run")
            return 0
        log.error("no findings; run `python -m eurepraxis_research.synthesise` first")
        return 1

    if not reformulate:
        done = set(db.problems.distinct("finding_id"))
        findings = [finding for finding in findings if finding["_id"] not in done]
    if not findings:
        log.info("every finding has been examined; use --reformulate to redo")
        return 0
    if limit:
        findings = findings[:limit]

    log.info("formulating problems from %d findings", len(findings))
    stored = 0

    for index, finding in enumerate(findings, start=1):
        gaps = list(db.gaps.find({"finding_id": finding["_id"]}))
        context = ProblemContext(finding=finding, gaps=gaps)
        if not context.has_gaps:
            log.info("  %d/%d  no gaps to ground a problem in", index, len(findings))
            continue

        try:
            problems = await formulate(context)
        except Exception as e:  # noqa: BLE001 - one finding must not stop the run
            log.error("finding %d/%d failed: %.140s", index, len(findings), e)
            continue

        for order, problem in enumerate(problems):
            gap_id = problem.gap_ids[0]
            db.problems.update_one(
                {"_id": f"{gap_id}:problem:{order}"},
                {
                    "$set": {
                        "gap_id": gap_id,
                        "gap_ids": problem.gap_ids,
                        "finding_id": finding["_id"],
                        "statement": problem.statement,
                        "would_address": problem.would_address,
                        "status": problem.status,
                        "derived_from": problem.gap_ids,
                        "paper_ids": finding.get("paper_ids", []),
                        "formulated_by": problem.formulated_by,
                        "formulated_at": datetime.now(UTC),
                    }
                },
                upsert=True,
            )
            stored += 1

        log.info(
            "  %d/%d  %d problems from %d gaps",
            index,
            len(findings),
            len(problems),
            len(gaps),
        )

    log.info("stored %d problems", stored)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Formulate research problems from gaps")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reformulate", action="store_true")
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.reformulate, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
