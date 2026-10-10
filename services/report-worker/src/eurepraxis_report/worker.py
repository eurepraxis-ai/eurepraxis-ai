"""Generate the research report."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from .projections import project
from .render import gather, render

log = logging.getLogger("eurepraxis.report")


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def run(question: str, run_id: str | None, out: Path | None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    db = database()

    paper_ids = None
    if run_id:
        record = db.runs.find_one({"_id": run_id})
        if record is None:
            log.error("no run %s", run_id)
            return 1
        question = record.get("question", question)
        paper_ids = record.get("paper_ids")

    report = gather(db, question, paper_ids)
    markdown = render(db, report)

    # Stored as a projection so the CLI never re-derives it, per the read-model
    # split in docs/ARCHITECTURE.md.
    db.reports.update_one(
        {"_id": run_id or "corpus"},
        {
            "$set": {
                "question": question,
                "markdown": markdown,
                "papers": report.corpus.papers,
                "claims": report.corpus.claims,
                "findings": len(report.findings),
                "contradictions": len(report.contradictions),
                "gaps": len(report.gaps),
                "generated_at": datetime.now(UTC),
            }
        },
        upsert=True,
    )
    if run_id:
        project(db, run_id)

    if out:
        out.write_text(markdown)
        log.info("wrote %s", out)
    else:
        print(markdown)

    log.info(
        "%d findings, %d contradictions, %d gaps from %d papers",
        len(report.findings),
        len(report.contradictions),
        len(report.gaps),
        report.corpus.papers,
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a research report")
    parser.add_argument("question", nargs="?", default="Research report")
    parser.add_argument("--run", default=None, help="scope the report to one run")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    return run(args.question, args.run, args.out)


if __name__ == "__main__":
    sys.exit(main())
