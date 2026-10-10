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

from . import storage
from .grobid import GrobidClient, GrobidError
from .html import passages_from_html
from .jats import parse as parse_jats
from .pdf import passages_from_pdf
from .tei import parse as parse_tei

log = logging.getLogger("eurepraxis.document")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def papers_for_run(db, run_id: str | None) -> list[str] | None:
    """Papers one investigation stored.

    ``None`` means no run was named, so the caller keeps the corpus. A missing
    run, or a run that ingested nothing, is an empty list.
    """
    if not run_id:
        return None
    run = db.runs.find_one({"_id": run_id}, {"paper_ids": 1})
    if run is None:
        return []
    return [str(paper_id) for paper_id in (run.get("paper_ids") or [])]


def document_query(reparse: bool, paper_ids: list[str] | None) -> dict:
    """Documents still waiting to be parsed, optionally one run's papers."""
    query: dict = {} if reparse else {"passages": None}
    if paper_ids is not None:
        query["paper_id"] = {"$in": paper_ids}
    return query


def parse_document(record: dict, grobid: GrobidClient | None, db) -> int:
    """Parse one stored document into passages. Returns the passage count."""
    media_type = record.get("media_type", "")
    data = storage.get(record["storage_key"])
    document_id = UUID(int=int(record["_id"][:32], 16))

    # Which parser ran is itself provenance: it is why a JATS passage has no
    # page, and a consumer needs to tell that apart from a parsing failure.
    if "pdf" in media_type:
        parser = "grobid"
        passages = []
        if grobid is not None:
            try:
                passages = parse_tei(grobid.process_fulltext(data), document_id)
            except GrobidError:
                passages = []
        # GROBID knows sections. When it is down or returns nothing, pages
        # are still better than skipping the document.
        if not passages:
            parser = "pymupdf"
            passages = passages_from_pdf(data, document_id)
    elif "html" in media_type:
        parser = "html"
        passages = passages_from_html(data.decode("utf-8", errors="replace"), document_id)
    elif "xml" in media_type:
        # Publisher-produced structure, so no GROBID round trip is needed.
        parser = "jats"
        passages = parse_jats(data.decode("utf-8", errors="replace"), document_id)
    else:
        log.info("skipping %s: %s is not supported", record["_id"][:12], media_type)
        return 0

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
            "parser": parser,
        }
        for p in passages
    )
    db.documents.update_one(
        {"_id": record["_id"]}, {"$set": {"passages": len(passages), "parser": parser}}
    )

    return len(passages)


def run(reparse: bool = False, limit: int | None = None, run_id: str | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()
    ids = papers_for_run(db, run_id)
    if run_id:
        log.info("scoped to run %s (%d papers)", run_id, len(ids or []))

    # GROBID is only needed for PDFs. A run over publisher XML should not be
    # blocked because a service it will never call is down.
    grobid: GrobidClient | None = GrobidClient(os.getenv("GROBID_URL", "http://localhost:8070"))
    if grobid is not None and not grobid.alive():
        log.warning(
            "GROBID is not reachable; PDFs will be read with PyMuPDF, "
            "which does not recover section headings "
            "(start GROBID with `docker compose up -d grobid`)"
        )
        grobid = None

    cursor = db.documents.find(document_query(reparse, ids))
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
    parser.add_argument("--run-id", default=None, help="only this investigation's papers")
    args = parser.parse_args()
    return run(reparse=args.reparse, limit=args.limit, run_id=args.run_id)


if __name__ == "__main__":
    sys.exit(main())
