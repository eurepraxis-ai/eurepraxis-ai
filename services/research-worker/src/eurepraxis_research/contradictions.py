"""Find how claims across papers relate, by retrieving candidates then judging.

Comparing a corpus pairwise is quadratic and unaffordable: 959 claims is over
459,000 pairs. Nearest-neighbour search over claim embeddings reduces that to a
few thousand worth a model's attention, which is the entire reason the vector
layer exists.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import sys
from collections import Counter
from datetime import UTC, datetime

from . import lexical, vectors
from .relate import INTERESTING, Candidate, Judgement, judge_batch
from .scope import announce, paper_ids, paper_query

log = logging.getLogger("eurepraxis.research")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


async def candidates_for(
    qdrant,
    db,
    claims: list[dict],
    neighbours: int,
    threshold: float,
) -> list[Candidate]:
    """Retrieve candidate pairs from both halves of hybrid search.

    Vector search reaches a claim only once it has been embedded, which costs
    an API call each and had covered a tenth of this corpus. A claim with no
    vector used to be skipped outright, so nine claims in ten could not take
    part in a single comparison. BM25 reaches all of them for nothing, so it
    runs for every claim and the vector leg adds to it where it can.

    A pair reachable from both ends, or by both retrievers, is judged once: the
    key is order-independent and the first find wins, with the source widened
    to record that both agreed it was worth looking at.
    """
    found: dict[str, Candidate] = {}
    lexical_ready = lexical.available()
    if not lexical_ready:
        log.warning("OpenSearch unreachable; falling back to embedded claims only")

    def remember(claim: dict, other_id: str, score: float, source: str) -> None:
        if other_id == claim["_id"]:
            return
        other = db.claims.find_one({"_id": other_id})
        if other is None:
            return

        candidate = Candidate(a=claim, b=other, similarity=score, source=source)
        existing = found.get(candidate.key)
        if existing is None:
            found[candidate.key] = candidate
        elif existing.source != source:
            # Both retrievers proposed it; the vector score is the comparable
            # one, so it is kept and the agreement is recorded.
            found[candidate.key] = Candidate(
                a=existing.a,
                b=existing.b,
                similarity=max(existing.similarity, score)
                if existing.source == "vector"
                else existing.similarity,
                source="both",
            )

    with lexical.client() if lexical_ready else contextlib.nullcontext() as text_client:
        for claim in claims:
            point = await qdrant.retrieve(
                collection_name=vectors.COLLECTION,
                ids=[vectors.point_id(claim["_id"])],
                with_vectors=True,
            )
            if point:
                for hit in await vectors.neighbours(
                    qdrant,
                    point[0].vector,
                    paper_id=claim["paper_id"],
                    limit=neighbours,
                    threshold=threshold,
                ):
                    remember(claim, hit["claim_id"], hit["score"], "vector")

            if not lexical_ready:
                continue

            try:
                hits = lexical.neighbours(
                    text_client,
                    claim.get("statement", ""),
                    paper_id=claim.get("paper_id"),
                    limit=neighbours,
                )
            except Exception as e:  # noqa: BLE001 - one claim must not stop the run
                log.debug("lexical lookup failed: %.80s", e)
                continue

            for hit in hits:
                remember(claim, hit["claim_id"], hit["score"], "lexical")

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
    run_id: str | None = None,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)

    query = {"embedded_at": {"$exists": True}}
    query.update(paper_query(ids))
    claims = list(db.claims.find(query))
    if not claims:
        if run_id:
            log.info("no embedded claims in this run")
            return 0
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
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()

    return asyncio.run(
        run(
            args.limit,
            args.neighbours,
            args.threshold,
            args.batch_size,
            args.concurrency,
            args.rejudge,
            args.run_id,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
