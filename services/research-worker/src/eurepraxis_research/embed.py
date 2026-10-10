"""Embed claims into Qdrant so they can be compared across papers."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime

from eurepraxis_llm import embedding_config, embeddings

from . import vectors
from .scope import announce, paper_ids, paper_query

log = logging.getLogger("eurepraxis.embed")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


async def run(batch_size: int, reembed: bool, run_id: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = paper_ids(db, run_id)
    announce(log, run_id, ids)

    query = {} if reembed else {"embedded_at": {"$exists": False}}
    query.update(paper_query(ids))
    claims = list(db.claims.find(query))
    if not claims:
        if run_id:
            log.info("no claims to embed in this run")
        else:
            log.info("every claim is embedded; use --reembed to redo")
        return 0

    config = embedding_config()
    provider = embeddings()
    qdrant = vectors.client()
    await vectors.ensure_collection(qdrant, config.dimensions)

    log.info(
        "embedding %d claims with %s/%s at %d dimensions",
        len(claims),
        config.provider,
        config.model,
        config.dimensions,
    )

    embedded = 0
    for start in range(0, len(claims), batch_size):
        batch = claims[start : start + batch_size]
        try:
            batch_vectors = await provider.embed([c["statement"] for c in batch])
        except Exception as e:  # noqa: BLE001 - one batch must not stop the run
            log.error("batch at %d failed: %.140s", start, e)
            continue

        await vectors.upsert(qdrant, batch, batch_vectors)
        db.claims.update_many(
            {"_id": {"$in": [c["_id"] for c in batch]}},
            {"$set": {"embedded_at": datetime.now(UTC)}},
        )
        embedded += len(batch)
        log.info("  %d/%d", embedded, len(claims))

    log.info("embedded %d claims", embedded)
    await qdrant.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Embed claims for similarity search")
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--reembed", action="store_true")
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return asyncio.run(run(args.batch_size, args.reembed, args.run_id))


if __name__ == "__main__":
    sys.exit(main())
