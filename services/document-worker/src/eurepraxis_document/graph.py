"""Build the citation graph from stored documents.

Runs over documents already retrieved, parses their reference lists, and links
a reference to a paper in the corpus when they share an identifier. What it
cannot link it still records: an unresolved reference is the most useful thing
here, because it names a paper the corpus does not yet have and that somebody
in it thought worth citing.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from datetime import UTC, datetime

from . import storage
from .citations import Citation, parse

log = logging.getLogger("eurepraxis.graph")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def known_papers(db) -> dict[str, str]:
    """Every identifier the corpus already holds, mapped to its paper.

    Built from the papers' own source records, so a paper found by DOI matches
    a reference that cites it by PMID.
    """
    index: dict[str, str] = {}

    for paper in db.papers.find({}, {"doi": 1, "source_ids": 1}):
        if paper.get("doi"):
            index[f"doi:{paper['doi'].lower()}"] = paper["_id"]
        for source in paper.get("source_ids", []):
            index[source if source.startswith("PMID:") else source.lower()] = paper["_id"]

    return index


def store(db, document: dict, citations: list[Citation], index: dict[str, str]) -> int:
    """Record a document's references, linking the ones the corpus holds."""
    if not citations:
        return 0

    citing = document["paper_id"]
    linked = 0

    db.citations.delete_many({"citing_paper_id": citing})
    records = []

    for position, citation in enumerate(citations):
        identifier = citation.identifier
        cited = index.get(identifier) if identifier else None
        # A paper citing itself is a numbering artefact, not an edge.
        if cited == citing:
            cited = None
        linked += bool(cited)

        records.append(
            {
                "_id": f"{citing}:{position}",
                "citing_paper_id": citing,
                "document_id": document["_id"],
                "position": position,
                "label": citation.label,
                "identifier": identifier,
                "resolvable": citation.resolvable,
                "doi": citation.doi,
                "pmid": citation.pmid,
                "arxiv": citation.arxiv,
                "title": citation.title,
                "year": citation.year,
                "authors": list(citation.authors),
                "raw": citation.raw,
                "cited_paper_id": cited,
            }
        )

    db.citations.insert_many(records)
    db.documents.update_one(
        {"_id": document["_id"]},
        {"$set": {"citations": len(records), "citations_parsed_at": datetime.now(UTC)}},
    )
    return linked


def expand(db, top: int) -> int:
    """Queue the most-cited papers the corpus does not hold, as leads.

    This is the payoff of the graph. A review's bibliography is an expert's
    judgement about what matters, and a work cited by several papers in a
    corpus is one that corpus is built on without containing. Queueing them as
    leads means they enter by the same path as everything else.
    """
    cited = Counter(
        c["resolvable"]
        for c in db.citations.find({"cited_paper_id": None, "resolvable": {"$ne": None}})
    )

    queued = 0
    for reference, count in cited.most_common(top):
        example = db.citations.find_one({"resolvable": reference})
        kind = "doi" if reference.startswith("10.") else "pmid"

        result = db.leads.update_one(
            {"_id": f"citation:{reference}"},
            {
                "$set": {
                    "source": "citation",
                    "channel": None,
                    "kind": kind,
                    "reference": reference,
                    "title_hint": (example or {}).get("title"),
                    "cited_by": count,
                    "harvested_at": datetime.now(UTC),
                },
                "$setOnInsert": {"status": "pending"},
            },
            upsert=True,
        )
        queued += int(result.upserted_id is not None)

    return queued


def run(limit: int | None, reparse: bool, expand_top: int) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    query = {} if reparse else {"citations": {"$exists": False}}
    documents = list(db.documents.find(query))
    if not documents:
        log.info("every document's references are parsed; use --reparse to redo")
        return 0
    if limit:
        documents = documents[:limit]

    index = known_papers(db)
    log.info("parsing references from %d documents", len(documents))

    total = linked = 0
    for document in documents:
        parser = document.get("parser") or (
            "grobid" if "pdf" in document.get("media_type", "") else "jats"
        )

        try:
            citations = parse(storage.get(document["storage_key"]), parser)
        except Exception as e:  # noqa: BLE001 - one document must not stop the run
            log.error("failed on %s: %.120s", document["_id"][:12], e)
            continue

        found = store(db, document, citations, index)
        total += len(citations)
        linked += found
        if citations:
            log.info(
                "  %s  %d references, %d already in the corpus",
                document["_id"][:12],
                len(citations),
                found,
            )

    log.info("%d references, %d linked to papers held", total, linked)

    # What the corpus cites but does not have is the list worth ingesting next.
    unheld = Counter(
        c["resolvable"]
        for c in db.citations.find({"cited_paper_id": None, "resolvable": {"$ne": None}})
    )
    log.info("%d distinct cited papers the corpus does not hold", len(unheld))
    for reference, count in unheld.most_common(5):
        log.info("  cited by %d: %s", count, reference)

    if expand_top:
        queued = expand(db, expand_top)
        log.info("queued %d new leads: `eurepraxis leads ingest`", queued)

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the citation graph")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reparse", action="store_true")
    parser.add_argument(
        "--expand",
        type=int,
        default=0,
        metavar="N",
        help="queue the N most-cited papers the corpus lacks, as leads",
    )
    args = parser.parse_args()
    return run(args.limit, args.reparse, args.expand)


if __name__ == "__main__":
    sys.exit(main())
