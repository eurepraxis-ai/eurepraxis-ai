"""Extract the limitations papers state about their own work.

A gap is what the literature has not established, and the most reliable
evidence for one is a paper saying so itself. Authors are candid in their
discussion sections about small samples, short follow-up and uncontrolled
confounders, and that candour is a better signal than anything inferred from
outside.

Reuses the claim extractor: only the prompt differs, and the same guard applies
— a limitation whose quote is not in its passage is discarded.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections import Counter
from datetime import UTC, datetime

from eurepraxis_prompts import EXTRACT_LIMITATIONS

from .extract import ExtractedClaim, extract_batch
from .scope import announce, paper_ids, paper_query
from .sections import scientific

log = logging.getLogger("eurepraxis.research")

#: Where authors state their own limitations. Scanning every passage would cost
#: several times as much to find the same statements, because limitations are
#: conventionally confined to these sections.
LIKELY_SECTIONS = (
    "limitation",
    "discussion",
    "conclusion",
    "strengths",
    "future",
    "implication",
)


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def candidate_passages(db, everywhere: bool, run_id: str | None = None) -> list[dict]:
    """Passages likely to state a limitation."""
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)
    passages = scientific(
        list(db.passages.find(paper_query(ids)).sort([("document_id", 1), ("ordinal", 1)]))
    )
    if everywhere:
        return passages

    return [
        p
        for p in passages
        if any(word in (p.get("section") or "").lower() for word in LIKELY_SECTIONS)
    ]


def store(db, limitations: list[ExtractedClaim]) -> None:
    db.limitations.insert_many(
        {
            "_id": f"{limit.passage_id}:lim:{index}",
            "passage_id": limit.passage_id,
            "document_id": limit.document_id,
            "paper_id": limit.paper_id,
            "statement": limit.statement,
            "quote": limit.quote,
            "status": limit.status.value,
            "provenance": limit.provenance.model_dump(mode="json"),
        }
        for index, limit in enumerate(limitations)
    )


async def run(
    limit: int | None,
    batch_size: int,
    concurrency: int,
    everywhere: bool,
    run_id: str | None = None,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    passages = candidate_passages(db, everywhere, run_id)
    done = set(db.limitations.distinct("passage_id"))
    passages = [p for p in passages if p["_id"] not in done]

    if not passages:
        log.info("no new passages to scan for limitations")
        return 0
    if limit:
        passages = passages[:limit]

    papers = {p["_id"]: p for p in db.papers.find({})}
    batches = [passages[i : i + batch_size] for i in range(0, len(passages), batch_size)]
    log.info("scanning %d passages in %d batches", len(passages), len(batches))

    gate = asyncio.Semaphore(concurrency)
    found: list[ExtractedClaim] = []
    rejected: Counter[str] = Counter()

    async def process(index: int, batch: list[dict]) -> None:
        paper = papers.get(batch[0]["paper_id"], {})
        source = paper.get("doi") or batch[0]["paper_id"]

        async with gate:
            try:
                ok, bad = await extract_batch(
                    batch, source=f"doi:{source}", prompt=EXTRACT_LIMITATIONS
                )
            except Exception as e:  # noqa: BLE001 - one batch must not stop the run
                log.error("batch %d/%d failed: %.140s", index + 1, len(batches), e)
                return

        found.extend(ok)
        rejected.update(r.reason for r in bad)
        log.info("batch %d/%d: %d limitations", index + 1, len(batches), len(ok))

    await asyncio.gather(*(process(i, b) for i, b in enumerate(batches)))

    if found:
        store(db, found)
    db.passages.update_many(
        {"_id": {"$in": [p["_id"] for p in passages]}},
        {"$set": {"limitations_scanned_at": datetime.now(UTC)}},
    )

    log.info("stored %d limitations from %d passages", len(found), len(passages))
    for reason, count in rejected.most_common():
        log.warning("rejected %d: %s", count, reason)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract limitations papers state")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument(
        "--everywhere",
        action="store_true",
        help="scan every passage, not only discussion and limitation sections",
    )
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(
        run(args.limit, args.batch_size, args.concurrency, args.everywhere, args.run_id)
    )


if __name__ == "__main__":
    sys.exit(main())
