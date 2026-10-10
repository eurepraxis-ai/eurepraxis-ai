"""Read the store and report what to do next."""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys

from .planner import Survey, actions, judgement_warning

log = logging.getLogger("eurepraxis.plan")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def survey(db) -> Survey:
    """Count the work waiting at every stage."""
    claims = db.claims.count_documents({})

    related = set(db.relations.distinct("claim_a")) | set(db.relations.distinct("claim_b"))
    searchable = db.claims.count_documents(
        {"$or": [{"indexed_at": {"$exists": True}}, {"embedded_at": {"$exists": True}}]}
    )

    supports = list(db.relations.find({"stance": "supports"}, {"claim_a": 1, "claim_b": 1}))
    in_findings = {
        claim
        for finding in db.findings.find({}, {"derived_from": 1})
        for claim in finding.get("derived_from", [])
    }
    supports_unused = sum(
        1 for r in supports if r["claim_a"] not in in_findings and r["claim_b"] not in in_findings
    )

    return Survey(
        claims=claims,
        unindexed=db.claims.count_documents({"indexed_at": {"$exists": False}}),
        unembedded=db.claims.count_documents({"embedded_at": {"$exists": False}}),
        unannotated=db.claims.count_documents({"entities": {"$exists": False}}),
        unextracted_passages=db.passages.count_documents({"extracted_at": {"$exists": False}}),
        unparsed_documents=db.documents.count_documents({"passages": {"$exists": False}}),
        uncompared=max(0, searchable - len(related)),
        supports_unused=supports_unused,
        findings_without_gaps=db.findings.count_documents(
            {"_id": {"$nin": db.gaps.distinct("finding_id")}}
        ),
        gaps_without_problems=db.gaps.count_documents(
            {"_id": {"$nin": db.problems.distinct("gap_id")}}
        ),
        problems_without_hypotheses=db.problems.count_documents(
            {"_id": {"$nin": db.hypotheses.distinct("problem_id")}}
        ),
        hypotheses_without_experiments=db.hypotheses.count_documents(
            {"_id": {"$nin": db.experiments.distinct("hypothesis_id")}}
        ),
        cited_not_held=len(db.citations.distinct("resolvable", {"cited_paper_id": None})),
        pending_leads=db.leads.count_documents({"status": "pending"}),
        judgements=db.judgements.count_documents({}),
    )


def run(execute: bool, top: int) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    plan = actions(survey(db))

    if not plan:
        print("Nothing is waiting. Every stage has processed what it was given.")
        return 0

    print(f"{'action':<14} {'waiting':>9}  {'cost':<8} why")
    print("-" * 78)
    for action in plan[:top]:
        print(f"{action.name:<14} {action.pending:>9,}  {action.cost:<8} {action.reason}")

    warning = judgement_warning(survey(db))
    if warning:
        print()
        print(warning)

    first = plan[0]
    print()
    print(f"next: {first.command}")

    if not execute:
        # Reporting is the default. A planner that acts before it is read is a
        # planner nobody checks.
        print("(pass --run to carry it out)")
        return 0

    print()
    log.info("running %s", first.name)
    completed = subprocess.run(first.command.split(), check=False)
    return completed.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Decide what the corpus needs next")
    parser.add_argument("--run", action="store_true", help="carry out the first action")
    parser.add_argument("--top", type=int, default=6)
    args = parser.parse_args()
    return run(args.run, args.top)


if __name__ == "__main__":
    sys.exit(main())
