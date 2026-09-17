"""Embed claims into Qdrant so they can be compared across papers."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from datetime import UTC, datetime

from eurepraxis_llm import embedding_config, embeddings
from pymongo import MongoClient

from . import vectors

log = logging.getLogger("eurepraxis.embed")


def database():
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    return MongoClient(uri)[os.getenv("MONGODB_DATABASE", "eurepraxis")]


async def run(batch_size: int, reembed: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    query = {} if reembed else {"embedded_at": {"$exists": False}}
    claims = list(db.claims.find(query))
    if not claims:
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
    args = parser.parse_args()
    return asyncio.run(run(args.batch_size, args.reembed))


if __name__ == "__main__":
    sys.exit(main())
