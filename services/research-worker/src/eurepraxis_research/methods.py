"""Extract methods from passages whose section says they are methods.

The quote check is the same one claims and limitations use. A method that
does not appear verbatim in its passage is discarded.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from datetime import UTC, datetime

from eurepraxis_prompts import EXTRACT_METHODS
from pymongo import MongoClient

from .extract import extract_batch

log = logging.getLogger("eurepraxis.research")


def method_passages(passages: list[dict]) -> list[dict]:
    """Passages whose section heading says they describe a method."""
    return [passage for passage in passages if "method" in (passage.get("section") or "").lower()]


def database():
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    return MongoClient(uri)[os.getenv("MONGODB_DATABASE", "eurepraxis")]


async def run(limit: int | None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    passages = method_passages(list(db.passages.find({})))
    if limit:
        passages = passages[:limit]
    if not passages:
        log.info("no method sections to read")
        return 0

    papers = {paper["_id"]: paper for paper in db.papers.find({})}
    stored = 0
    for index, passage in enumerate(passages):
        paper = papers.get(passage["paper_id"], {})
        source = paper.get("doi") or passage["paper_id"]
        try:
            accepted, _rejected = await extract_batch(
                [passage], source=f"doi:{source}", prompt=EXTRACT_METHODS
            )
        except Exception as exc:  # noqa: BLE001 - one passage must not stop the run
            log.error("passage %d failed: %.140s", index, exc)
            continue
        for order, method in enumerate(accepted):
            db.methods.update_one(
                {"_id": f"{passage['_id']}:method:{order}"},
                {
                    "$set": {
                        "paper_id": passage["paper_id"],
                        "passage_id": passage["_id"],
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
    log.info("stored %d methods from %d passages", stored, len(passages))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract methods papers state")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    return asyncio.run(run(args.limit))


if __name__ == "__main__":
    sys.exit(main())
