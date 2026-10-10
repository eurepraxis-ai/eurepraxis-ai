"""Index claims for BM25 search.

Unlike embedding, this costs no API calls, so the whole corpus can be indexed
in one pass regardless of how far embedding has got.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import UTC, datetime

from . import lexical

log = logging.getLogger("eurepraxis.lexical")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def run(batch_size: int, reindex: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not lexical.available():
        log.error(
            "OpenSearch is not reachable at %s; start it with `docker compose up -d opensearch`",
            lexical.base_url(),
        )
        return 1

    db = database()
    query = {} if reindex else {"indexed_at": {"$exists": False}}
    total = db.claims.count_documents(query)
    if not total:
        log.info("every claim is indexed; use --reindex to redo")
        return 0

    with lexical.client() as client:
        lexical.ensure_index(client)
        log.info("indexing %d claims", total)

        written = 0
        cursor = db.claims.find(query).batch_size(batch_size)
        batch: list[dict] = []

        for claim in cursor:
            batch.append(claim)
            if len(batch) < batch_size:
                continue
            written += _flush(db, client, batch)
            log.info("  %d/%d", written, total)
            batch = []

        if batch:
            written += _flush(db, client, batch)

        # Refresh so a search immediately after indexing sees the documents.
        client.post(f"{lexical.base_url()}/{lexical.INDEX}/_refresh")

    log.info("indexed %d claims", written)
    return 0


def _flush(db, client, batch: list[dict]) -> int:
    count = lexical.index(client, batch)
    db.claims.update_many(
        {"_id": {"$in": [c["_id"] for c in batch]}},
        {"$set": {"indexed_at": datetime.now(UTC)}},
    )
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description="Index claims for BM25 search")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--reindex", action="store_true")
    args = parser.parse_args()
    return run(args.batch_size, args.reindex)


if __name__ == "__main__":
    sys.exit(main())
