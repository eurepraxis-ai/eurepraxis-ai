"""Find how claims across papers relate, by retrieving candidates then judging.

Comparing a corpus pairwise is quadratic and unaffordable: 959 claims is over
459,000 pairs. Nearest-neighbour search over claim embeddings reduces that to a
few thousand worth a model's attention, which is the entire reason the vector
layer exists.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from collections import Counter
from datetime import UTC, datetime

from pymongo import MongoClient

from . import vectors
from .relate import INTERESTING, Candidate, Judgement, judge_batch

log = logging.getLogger("eurepraxis.research")


def database():
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    return MongoClient(uri)[os.getenv("MONGODB_DATABASE", "eurepraxis")]


async def candidates_for(
    qdrant,
    db,
    claims: list[dict],
    neighbours: int,
    threshold: float,
) -> list[Candidate]:
    """Retrieve candidate pairs, one claim at a time, deduplicated.

    A pair reachable from both ends would otherwise be judged twice, at double
    the cost, with no guarantee the two answers agree.
    """
    found: dict[str, Candidate] = {}

    for claim in claims:
        point = await qdrant.retrieve(
            collection_name=vectors.COLLECTION,
            ids=[vectors.point_id(claim["_id"])],
            with_vectors=True,
        )
        if not point:
            continue

        for hit in await vectors.neighbours(
            qdrant,
            point[0].vector,
            paper_id=claim["paper_id"],
            limit=neighbours,
            threshold=threshold,
        ):
            other = db.claims.find_one({"_id": hit["claim_id"]})
            if other is None:
                continue

            candidate = Candidate(a=claim, b=other, similarity=hit["score"])
            found.setdefault(candidate.key, candidate)

    return list(found.values())


def store(db, judgements: list[Judgement]) -> int:
    """Persist the judgements worth keeping."""
    interesting = [j for j in judgements if j.stance in INTERESTING]
    if not interesting:
        return 0

    for j in interesting:
        db.relations.update_one(
            {"_id": j.candidate.key},
            {
                "$set": {
                    "claim_a": j.candidate.a["_id"],
                    "claim_b": j.candidate.b["_id"],
                    "paper_a": j.candidate.a["paper_id"],
                    "paper_b": j.candidate.b["paper_id"],
                    "stance": j.stance.value,
                    "reasoning": j.reasoning,
                    "confidence": j.confidence,
                    "similarity": j.candidate.similarity,
                    "judged_by": j.judged_by,
                    "judged_at": datetime.now(UTC),
                }
            },
            upsert=True,
        )
    return len(interesting)


async def run(
    limit: int | None,
    neighbours: int,
    threshold: float,
    batch_size: int,
    concurrency: int,
    rejudge: bool,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    claims = list(db.claims.find({"embedded_at": {"$exists": True}}))
    if not claims:
        log.error("no embedded claims; run `python -m eurepraxis_research.embed` first")
        return 1
    if limit:
        claims = claims[:limit]

    qdrant = vectors.client()
    log.info("retrieving candidates for %d claims", len(claims))
    pairs = await candidates_for(qdrant, db, claims, neighbours, threshold)

    if not rejudge:
        seen = {r["_id"] for r in db.relations.find({}, {"_id": 1})}
        pairs = [p for p in pairs if p.key not in seen]

    if not pairs:
        log.info("no new candidate pairs above similarity %.2f", threshold)
        await qdrant.close()
        return 0

    batches = [pairs[i : i + batch_size] for i in range(0, len(pairs), batch_size)]
    log.info(
        "judging %d candidate pairs in %d batches (from %d possible pairs)",
        len(pairs),
        len(batches),
        len(claims) * (len(claims) - 1) // 2,
    )

    gate = asyncio.Semaphore(concurrency)
    stances: Counter[str] = Counter()
    stored = 0

    async def process(index: int, batch: list[Candidate]) -> None:
        nonlocal stored
        async with gate:
            try:
                judgements = await judge_batch(batch)
            except Exception as e:  # noqa: BLE001 - one batch must not stop the run
                log.error("batch %d/%d failed: %.140s", index + 1, len(batches), e)
                return

        stances.update(j.stance.value for j in judgements)
        stored += store(db, judgements)
        log.info(
            "batch %d/%d: %s",
            index + 1,
            len(batches),
            ", ".join(
                f"{n} {s}" for s, n in Counter(j.stance.value for j in judgements).most_common()
            )
            or "nothing",
        )

    await asyncio.gather(*(process(i, b) for i, b in enumerate(batches)))

    log.info("stored %d relations", stored)
    for stance, count in stances.most_common():
        log.info("  %-12s %d", stance, count)

    await qdrant.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Judge how claims relate across papers")
    parser.add_argument("--limit", type=int, default=None, help="claims to start from")
    parser.add_argument("--neighbours", type=int, default=4)
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.88,
        help="minimum cosine similarity for a candidate pair",
    )
    parser.add_argument("--batch-size", type=int, default=8)
    # Judging is quota-bound rather than latency-bound: two workers racing
    # into a rate limit finish later than one that never trips it.
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--rejudge", action="store_true")
    args = parser.parse_args()

    return asyncio.run(
        run(
            args.limit,
            args.neighbours,
            args.threshold,
            args.batch_size,
            args.concurrency,
            args.rejudge,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
