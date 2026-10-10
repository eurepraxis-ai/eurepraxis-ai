"""Limit a stage to the papers one investigation stored.

``research start`` passes ``--run-id``. A manual run without that flag still
walks the corpus, which is how a backfill is done. A run id that is missing,
or a run that ingested nothing, matches no papers: an empty list, not the corpus.
"""

from __future__ import annotations

import logging


def paper_ids(db, run_id: str | None) -> list[str] | None:
    """Papers for one run.

    ``None`` means the caller did not name a run. An empty list means the run
    is missing or stored no papers.
    """
    if not run_id:
        return None
    run = db.runs.find_one({"_id": run_id}, {"paper_ids": 1})
    if run is None:
        return []
    return [str(paper_id) for paper_id in (run.get("paper_ids") or [])]


def paper_query(ids: list[str] | None, field: str = "paper_id") -> dict:
    """Mongo filter for those papers. An omitted run adds nothing."""
    if ids is None:
        return {}
    return {field: {"$in": ids}}


def announce(log: logging.Logger, run_id: str | None, ids: list[str] | None) -> None:
    """Say which run a stage is reading, when one was named."""
    if not run_id:
        return
    log.info("scoped to run %s (%d papers)", run_id, len(ids or []))
