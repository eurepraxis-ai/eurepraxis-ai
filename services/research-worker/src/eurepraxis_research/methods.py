"""Extract methods from passages whose section says they are methods.

The quote check is the same one claims and limitations use. A method that
does not appear verbatim in its passage is discarded.

A passage that yields nothing is marked scanned. Without that mark the next
investigation would pay for the same empty passage again. A passage that
already has stored methods is not sent either.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime
from itertools import groupby

from eurepraxis_llm import provider
from eurepraxis_prompts import EXTRACT_METHODS

from .extract import extract_batch
from .scope import announce, paper_ids, paper_query

log = logging.getLogger("eurepraxis.research")


def method_passages(passages: list[dict]) -> list[dict]:
    """Passages whose section heading says they describe a method."""
    return [passage for passage in passages if "method" in (passage.get("section") or "").lower()]


def pending_method_passages(passages: list[dict], done_ids: set[str]) -> list[dict]:
    """Method sections that have not been stored and have not been scanned."""
    pending = []
    for passage in method_passages(passages):
        if passage.get("_id") in done_ids:
            continue
        if passage.get("methods_scanned_at"):
            continue
        pending.append(passage)
    return pending


def batches_for(passages: list[dict], batch_size: int) -> list[list[dict]]:
    """Keep each batch inside one paper so the recorded source stays that paper."""
    ordered = sorted(
        passages,
        key=lambda passage: (
            passage.get("paper_id") or "",
            passage.get("document_id") or "",
            passage.get("ordinal") or 0,
        ),
    )
    batches: list[list[dict]] = []
    for _, group in groupby(ordered, key=lambda passage: passage.get("paper_id")):
        chunk = list(group)
        batches.extend(
            chunk[start : start + batch_size] for start in range(0, len(chunk), batch_size)
        )
    return batches


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


async def run(
    limit: int | None,
    batch_size: int = 8,
    concurrency: int = 2,
    run_id: str | None = None,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)

    query = paper_query(ids)
    query["section"] = {"$regex": "method", "$options": "i"}
    passages = pending_method_passages(
        list(db.passages.find(query)),
        set(db.methods.distinct("passage_id", paper_query(ids))),
    )
    if limit:
        passages = passages[:limit]
    if not passages:
        log.info("no method sections to read")
        return 0

    papers = {
        paper["_id"]: paper
        for paper in db.papers.find({"_id": {"$in": list({p["paper_id"] for p in passages})}})
    }
    batches = batches_for(passages, batch_size)
    log.info("reading %d method passages in %d batches", len(passages), len(batches))

    # One client for the stage. A new client per passage leaves connections
    # in CLOSE_WAIT for the whole run.
    llm = provider(tier=EXTRACT_METHODS.tier)
    gate = asyncio.Semaphore(concurrency)
    stored = 0

    async def process(index: int, batch: list[dict]) -> None:
        nonlocal stored
        paper = papers.get(batch[0]["paper_id"], {})
        source = paper.get("doi") or batch[0]["paper_id"]
        async with gate:
            try:
                accepted, _rejected = await extract_batch(
                    batch,
                    source=f"doi:{source}",
                    prompt=EXTRACT_METHODS,
                    llm=llm,
                )
            except Exception as exc:  # noqa: BLE001 - one batch must not stop the run
                log.error("batch %d/%d failed: %.140s", index + 1, len(batches), exc)
                return

        by_passage: dict[str, list] = {}
        for method in accepted:
            by_passage.setdefault(method.passage_id, []).append(method)
        passage_by_id = {passage["_id"]: passage for passage in batch}
        for passage_id, methods in by_passage.items():
            passage = passage_by_id[passage_id]
            for order, method in enumerate(methods):
                db.methods.update_one(
                    {"_id": f"{passage_id}:method:{order}"},
                    {
                        "$set": {
                            "paper_id": passage["paper_id"],
                            "passage_id": passage_id,
                            "statement": method.statement,
                            "quote": method.quote,
                            "status": method.status.value,
                            "extracted_by": method.provenance.extracted_by,
                            "extracted_at": datetime.now(UTC),
                        }
                    },
                    upsert=True,
                )
                stored += 1
        # Mark the batch only after a successful read, including a read that
        # accepted nothing. A failed batch stays unmarked and is retried.
        db.passages.update_many(
            {"_id": {"$in": [passage["_id"] for passage in batch]}},
            {"$set": {"methods_scanned_at": datetime.now(UTC)}},
        )
        log.info("batch %d/%d: %d methods", index + 1, len(batches), len(accepted))

    await asyncio.gather(*(process(index, batch) for index, batch in enumerate(batches)))
    log.info("stored %d methods from %d passages", stored, len(passages))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract methods papers state")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.limit, args.batch_size, args.concurrency, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
