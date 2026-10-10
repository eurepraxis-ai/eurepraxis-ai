"""Research worker: passages become claims, with provenance that is verified.

Runs extraction over stored passages in batches. Batching is not only an
efficiency measure: free-tier quotas are counted per request, so one call per
passage would exhaust a day's allowance on a single paper.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections import Counter
from datetime import UTC, datetime

from .extract import ExtractedClaim, Rejected, extract_batch
from .scope import announce, paper_query
from .scope import paper_ids as investigation_papers
from .sections import scientific

log = logging.getLogger("eurepraxis.research")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def batched(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def store(db, claims: list[ExtractedClaim]) -> None:
    db.claims.insert_many(
        {
            "_id": f"{c.passage_id}:{i}",
            "passage_id": c.passage_id,
            "document_id": c.document_id,
            "paper_id": c.paper_id,
            "statement": c.statement,
            "quote": c.quote,
            "status": c.status.value,
            "provenance": c.provenance.model_dump(mode="json"),
        }
        for i, c in enumerate(claims)
    )


def mark_extracted(db, passages: list[dict]) -> None:
    """Record that these passages were processed, whatever the yield."""
    db.passages.update_many(
        {"_id": {"$in": [p["_id"] for p in passages]}},
        {"$set": {"extracted_at": datetime.now(UTC)}},
    )


async def run(
    document_id: str | None,
    limit: int | None,
    batch_size: int,
    concurrency: int,
    reextract: bool,
    run_id: str | None = None,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = investigation_papers(db, run_id)
    announce(log, run_id, ids)

    query = {"document_id": document_id} if document_id else {}
    query.update(paper_query(ids))
    # Sorted by document first, so a batch holds one paper's consecutive
    # passages: unambiguous to number, and better context to extract from.
    passages = list(db.passages.find(query).sort([("document_id", 1), ("ordinal", 1)]))
    if not passages:
        if run_id:
            log.error("no passages for run %s", run_id)
        else:
            log.error("no passages found; run the document worker first")
        return 1

    if not reextract:
        # Attempted, not "has claims": a heading or figure caption asserts
        # nothing, and extracting nothing from it is a correct answer. Keying
        # off claims would re-spend a request on every such passage, forever.
        passages = [p for p in passages if not p.get("extracted_at")]
        if not passages:
            log.info("every passage has been extracted; use --reextract to redo")
            return 0

    # Boilerplate corroborates perfectly across papers, so extracting from it
    # produces the best-supported nonsense in the corpus.
    before = len(passages)
    passages = scientific(passages)
    if before != len(passages):
        log.info("skipping %d passages in administrative sections", before - len(passages))

    if limit:
        passages = passages[:limit]

    # The paper's own identifier is the provenance source, not the passage's.
    paper_ids = {p["paper_id"] for p in passages}
    papers = {p["_id"]: p for p in db.papers.find({"_id": {"$in": list(paper_ids)}})}

    batches = batched(passages, batch_size)
    log.info(
        "extracting from %d passages in %d batches of %d",
        len(passages),
        len(batches),
        batch_size,
    )

    # Bounded concurrency: quotas are low, and a burst that trips the rate
    # limiter costs more in retries than it saves in wall time.
    gate = asyncio.Semaphore(concurrency)
    accepted: list[ExtractedClaim] = []
    rejected: list[Rejected] = []

    async def process(index: int, batch: list[dict]) -> None:
        paper = papers.get(batch[0]["paper_id"], {})
        source = paper.get("doi") or batch[0]["paper_id"]

        async with gate:
            try:
                ok, bad = await extract_batch(batch, source=f"doi:{source}")
            except Exception as e:  # noqa: BLE001 - one batch must not stop the run
                log.error("batch %d/%d failed: %s", index + 1, len(batches), e)
                return

        accepted.extend(ok)
        rejected.extend(bad)
        mark_extracted(db, batch)
        log.info(
            "batch %d/%d: %d claims, %d rejected",
            index + 1,
            len(batches),
            len(ok),
            len(bad),
        )

    await asyncio.gather(*(process(i, b) for i, b in enumerate(batches)))

    if accepted:
        store(db, accepted)

    log.info("stored %d claims from %d passages", len(accepted), len(passages))
    if rejected:
        # Rejections are reported rather than swallowed: a high rate means the
        # prompt or the model is inventing provenance, which is worth knowing.
        for reason, count in Counter(r.reason for r in rejected).most_common():
            log.warning("rejected %d: %s", count, reason)
        for r in rejected[:3]:
            log.warning("  e.g. %s - %s", r.reason, r.detail)

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract claims from stored passages")
    parser.add_argument("--document", default=None, help="content hash of one document")
    parser.add_argument("--limit", type=int, default=None, help="passages to process")
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--reextract", action="store_true")
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()

    return asyncio.run(
        run(
            args.document,
            args.limit,
            args.batch_size,
            args.concurrency,
            args.reextract,
            args.run_id,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
