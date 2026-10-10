"""Annotate claims with the biological entities they name.

An entity link is the most precise retrieval signal available here. Two claims
sharing vocabulary may be about anything; two claims naming rs1427407 are about
the same variant. Entities are therefore stored on the claim and indexed, so a
corpus can be read by gene rather than only by similarity.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from datetime import UTC, datetime

from .biology import entities

log = logging.getLogger("eurepraxis.biology")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def run(limit: int | None, reannotate: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    query = {} if reannotate else {"entities": {"$exists": False}}
    total = db.claims.count_documents(query)
    if not total:
        log.info("every claim is annotated; use --reannotate to redo")
        return 0

    cursor = db.claims.find(query, {"statement": 1, "quote": 1, "paper_id": 1})
    if limit:
        cursor = cursor.limit(limit)

    log.info("annotating %d claims", total if not limit else min(limit, total))
    kinds: Counter[str] = Counter()
    annotated = carrying = 0

    for claim in cursor:
        # Both the assertion and the sentence behind it: a symbol often appears
        # in the source wording and is paraphrased out of the claim.
        text = f"{claim.get('statement', '')} {claim.get('quote', '')}"
        found = entities(text)
        kinds.update(entity.kind for entity in found)

        db.claims.update_one(
            {"_id": claim["_id"]},
            {
                "$set": {
                    "entities": [
                        {"kind": e.kind, "symbol": e.symbol, "label": e.label} for e in found
                    ],
                    "entity_keys": [e.key for e in found],
                    "annotated_at": datetime.now(UTC),
                }
            },
        )
        annotated += 1
        carrying += bool(found)

    db.claims.create_index([("entity_keys", 1)])

    log.info("annotated %d claims; %d name an entity", annotated, carrying)
    for kind, count in kinds.most_common():
        log.info("  %-9s %d", kind, count)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Annotate claims with biological entities")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reannotate", action="store_true")
    args = parser.parse_args()
    return run(args.limit, args.reannotate)


if __name__ == "__main__":
    sys.exit(main())
