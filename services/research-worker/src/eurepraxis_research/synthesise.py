"""Turn corroborated claims into findings."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime

from .findings import assess_independence, cluster, synthesise
from .scope import announce, paper_ids, paper_query

log = logging.getLogger("eurepraxis.research")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


async def run(limit: int | None, resynthesise: bool, run_id: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)

    if ids is None:
        supports = list(db.relations.find({"stance": "supports"}))
    else:
        # Relations that include one of this run's claims. Requiring both sides
        # would drop the neighbour paper a one-paper run was compared with,
        # and a finding needs a second paper.
        owned = [claim["_id"] for claim in db.claims.find(paper_query(ids), {"_id": 1})]
        supports = list(
            db.relations.find(
                {
                    "stance": "supports",
                    "$or": [
                        {"claim_a": {"$in": owned}},
                        {"claim_b": {"$in": owned}},
                    ],
                }
            )
        )
    if not supports:
        if run_id:
            log.info("no supporting relations in this run")
            return 0
        log.error(
            "no supporting relations; run `python -m eurepraxis_research.contradictions` first"
        )
        return 1

    claim_ids = {r["claim_a"] for r in supports} | {r["claim_b"] for r in supports}
    claims_by_id = {c["_id"]: c for c in db.claims.find({"_id": {"$in": list(claim_ids)}})}

    clusters = cluster(supports, claims_by_id)
    if not resynthesise:
        existing = {f["_id"] for f in db.findings.find({}, {"_id": 1})}
        clusters = [c for c in clusters if c.key not in existing]

    if not clusters:
        log.info("no new corroborated clusters; use --resynthesise to redo")
        return 0
    if limit:
        clusters = clusters[:limit]

    log.info(
        "synthesising %d findings from %d supporting relations",
        len(clusters),
        len(supports),
    )

    stored = 0
    for index, group in enumerate(clusters, start=1):
        papers = list(db.papers.find({"_id": {"$in": list(group.paper_ids)}}))
        independence = assess_independence(papers)

        try:
            result = await synthesise(group)
        except Exception as e:  # noqa: BLE001 - one cluster must not stop the run
            log.error("cluster %d/%d failed: %.140s", index, len(clusters), e)
            continue

        if result is None:
            log.warning("cluster %d/%d produced nothing", index, len(clusters))
            continue

        db.findings.update_one(
            {"_id": group.key},
            {
                "$set": {
                    **result,
                    # The claims this rests on: `eurepraxis explain` walks back
                    # through these to the sentences they were drawn from.
                    "derived_from": [c["_id"] for c in group.claims],
                    "paper_ids": sorted(group.paper_ids),
                    "relation_ids": group.relation_ids,
                    "papers": independence.papers,
                    "shared_authors": independence.shared_authors,
                    "independent": independence.independent,
                    "synthesised_at": datetime.now(UTC),
                }
            },
            upsert=True,
        )
        stored += 1
        log.info(
            "  %d/%d  %s  %.70s",
            index,
            len(clusters),
            independence.describe(),
            result["statement"],
        )

    log.info("stored %d findings", stored)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Synthesise findings from corroborated claims")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resynthesise", action="store_true")
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.resynthesise, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
