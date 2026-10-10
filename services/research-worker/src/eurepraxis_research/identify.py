"""Run gap identification over the findings."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime

from .gaps import GapContext, identify
from .scope import announce, paper_query
from .scope import paper_ids as investigation_papers

log = logging.getLogger("eurepraxis.research")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def context_for(db, finding: dict) -> GapContext:
    """Gather what a finding's gaps must be grounded in.

    Limitations come from the papers that support the finding, not from the
    corpus at large: a limitation of an unrelated study says nothing about this
    finding, and citing one would make the gap look grounded while not being.
    """
    paper_ids = finding.get("paper_ids", [])
    limitations = list(db.limitations.find({"paper_id": {"$in": paper_ids}}))

    claim_ids = finding.get("derived_from", [])
    disagreements = list(
        db.relations.find(
            {
                "stance": {"$in": ["contradicts", "qualifies"]},
                "$or": [
                    {"claim_a": {"$in": claim_ids}},
                    {"claim_b": {"$in": claim_ids}},
                ],
            }
        )
    )

    return GapContext(finding=finding, limitations=limitations, disagreements=disagreements)


async def run(limit: int | None, reidentify: bool, run_id: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = investigation_papers(db, run_id)
    announce(log, run_id, ids)

    findings = list(db.findings.find(paper_query(ids, "paper_ids")))
    if not findings:
        if run_id:
            log.info("no findings in this run")
            return 0
        log.error("no findings; run `python -m eurepraxis_research.synthesise` first")
        return 1

    if not reidentify:
        done = set(db.gaps.distinct("finding_id"))
        findings = [f for f in findings if f["_id"] not in done]
    if not findings:
        log.info("every finding has been examined; use --reidentify to redo")
        return 0
    if limit:
        findings = findings[:limit]

    log.info("examining %d findings for gaps", len(findings))
    stored = 0
    ungrounded = 0

    for index, finding in enumerate(findings, start=1):
        context = context_for(db, finding)
        if not context.has_grounds:
            log.info("  %d/%d  no stated limitations to ground a gap in", index, len(findings))
            continue

        try:
            gaps = await identify(context)
        except Exception as e:  # noqa: BLE001 - one finding must not stop the run
            log.error("finding %d/%d failed: %.140s", index, len(findings), e)
            continue

        for order, gap in enumerate(gaps):
            db.gaps.update_one(
                {"_id": f"{finding['_id']}:gap:{order}"},
                {
                    "$set": {
                        "finding_id": finding["_id"],
                        "statement": gap.statement,
                        "would_close_it": gap.would_close_it,
                        "confidence": gap.confidence,
                        "status": gap.status,
                        "derived_from": gap.limitation_ids + gap.relation_ids,
                        "limitation_ids": gap.limitation_ids,
                        "relation_ids": gap.relation_ids,
                        "paper_ids": finding.get("paper_ids", []),
                        "identified_by": gap.identified_by,
                        "identified_at": datetime.now(UTC),
                    }
                },
                upsert=True,
            )
            stored += 1

        log.info(
            "  %d/%d  %d gaps from %d limitations, %d disagreements",
            index,
            len(findings),
            len(gaps),
            len(context.limitations),
            len(context.disagreements),
        )

    log.info("stored %d gaps", stored)
    if ungrounded:
        log.warning("%d gaps discarded as ungrounded", ungrounded)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Identify gaps the literature leaves open")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reidentify", action="store_true")
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.reidentify, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
