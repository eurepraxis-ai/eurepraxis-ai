"""Document worker: stored documents become passages with provenance.

Ingestion (Rust) retrieves and stores the bytes; this worker turns them into
addressable passages that a claim can be anchored to. It is the step that makes
`Provenance(section=..., page=...)` possible at all.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from uuid import UUID

from pymongo import MongoClient

from . import storage
from .grobid import GrobidClient, GrobidError
from .tei import parse

log = logging.getLogger("eurepraxis.document")


def database():
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    return MongoClient(uri)[os.getenv("MONGODB_DATABASE", "eurepraxis")]


def parse_document(record: dict, grobid: GrobidClient, db) -> int:
    """Parse one stored document into passages. Returns the passage count."""
    media_type = record.get("media_type", "")

    # JATS from Europe PMC is already structured but carries no page numbers,
    # so it needs its own parser rather than being pushed through GROBID.
    # Until that exists, only PDFs are parsed.
    if "pdf" not in media_type:
        log.info("skipping %s: %s is not yet supported", record["_id"][:12], media_type)
        return 0

    data = storage.get(record["storage_key"])
    tei = grobid.process_fulltext(data)

    document_id = UUID(int=int(record["_id"][:32], 16))
    passages = parse(tei, document_id)
    if not passages:
        log.warning("no passages parsed from %s", record["_id"][:12])
        return 0

    db.passages.delete_many({"document_id": record["_id"]})
    db.passages.insert_many(
        {
            "_id": str(p.id),
            "document_id": record["_id"],
            "paper_id": record["paper_id"],
            "ordinal": p.ordinal,
            "text": p.text,
            "section": p.section,
            "page": p.page,
        }
        for p in passages
    )
    db.documents.update_one({"_id": record["_id"]}, {"$set": {"passages": len(passages)}})

    return len(passages)


def run(reparse: bool = False, limit: int | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    grobid = GrobidClient(os.getenv("GROBID_URL", "http://localhost:8070"))
    if not grobid.alive():
        log.error("GROBID is not reachable; start it with `docker compose up -d grobid`")
        return 1

    query = {} if reparse else {"passages": None}
    cursor = db.documents.find(query)
    if limit:
        cursor = cursor.limit(limit)

    total = 0
    for record in cursor:
        try:
            count = parse_document(record, grobid, db)
        except GrobidError as e:
            # One unparseable document must not stop the batch.
            log.error("failed on %s: %s", record["_id"][:12], e)
            continue

        if count:
            log.info("%s -> %d passages", record["storage_key"], count)
            total += count

    log.info("done: %d passages", total)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse stored documents into passages")
    parser.add_argument("--reparse", action="store_true", help="re-parse already-parsed documents")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    return run(reparse=args.reparse, limit=args.limit)


if __name__ == "__main__":
    sys.exit(main())
