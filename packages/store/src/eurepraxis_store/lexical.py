"""Claim wording search without a search cluster.

Hosted runs use OpenSearch. Locally this uses SQLite's FTS5, which implements
BM25 over a porter-stemmed index — close to the `english` analyzer in intent,
and reached without a JVM.

Two honest limits, because this is the one adapter that is not equivalent to
what it replaces:

The stemming is similar, not identical. Porter strips suffixes, so reduce,
reducing and reduced all match, but it is not a lemmatiser: children does not
match child, nor crises crisis. OpenSearch's english analyzer is also
Porter-based and will agree most of the time, and sometimes will not.

The scores are not comparable at all. BM25 is corpus-relative in both, and
FTS5 returns a rank where more negative is better while OpenSearch returns a
positive score. So the floor that keeps a judge from paying to read formulaic
method language has to be set separately per backend; it cannot be carried
across, and pretending otherwise would silently change what gets judged.

The statement is weighted above the quote for the same reason as the hosted
query: the quote is the source's own wording, and matching it rewards papers
that happen to share phrasing rather than papers that assert the same thing.
"""

from __future__ import annotations

import re
import sqlite3
import threading
from pathlib import Path

from eurepraxis_store import data_dir

INDEX = "claims"

#: No floor, and that is a measured decision rather than an omission.
#:
#: The hosted floor exists to stop a judge paying to read formulaic method
#: language, which scores highly against itself while saying nothing. On
#: OpenSearch that is 12.0. FTS5's bm25() is a different, negative scale, so
#: the number cannot be carried across and had to be measured.
#:
#: Measured over the real 24,957-claim corpus — 500 sampled claims, ~10,000
#: hits, classifying a hit by whether its own statement is formulaic:
#:
#:   formulaic hits   p50 19.2  p90 32.8  max 43.4
#:   substantive hits p50 19.6  p90 28.1  max 76.5
#:
#: The distributions sit on top of each other, so no floor separates them.
#: At 30 it keeps 6.9% of substantive hits and 15.5% of formulaic ones —
#: worse than useless, since it preferentially keeps the boilerplate. Only 1%
#: of hits were formulaic at all, so the problem is also small here.
#:
#: So the judge is the only filter locally, which is what the hosted comment
#: already says it really is. A number picked to look like a threshold would
#: be fabricated precision that quietly discards real candidates.
MIN_SCORE = 0.0

#: FTS5 MATCH is a query language: AND, OR, NOT, NEAR, `*`, `:`, `-` and
#: quotes all mean something in it. A claim statement passed in raw is at best
#: a syntax error and at worst a query that means something else, so only
#: word characters survive.
_WORD = re.compile(r"[0-9A-Za-z]+")

#: Terms carried by nearly every claim, which contribute nothing to finding
#: the ones that share real wording.
_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "for",
        "from",
        "had",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "there",
        "these",
        "this",
        "to",
        "was",
        "were",
        "which",
        "with",
    ]
)


def available() -> bool:
    """Whether FTS5 is compiled into this interpreter's SQLite.

    Checked rather than assumed, so a build without it keeps working on
    vectors alone instead of failing, which is how the hosted path treats an
    unreachable OpenSearch.
    """
    try:
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        connection.close()
        return True
    except sqlite3.OperationalError:
        return False


def terms(text: str) -> list[str]:
    """The words worth searching for, in FTS5's syntax."""
    found = []
    for word in _WORD.findall(text or ""):
        lowered = word.lower()
        if len(lowered) > 1 and lowered not in _STOPWORDS:
            found.append(lowered)
    return found


def match_query(text: str) -> str:
    """An OR of the terms, which is what a `match` query does hosted."""
    return " OR ".join(f'"{term}"' for term in terms(text))


class LocalLexicalIndex:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else data_dir() / "lexical.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path), check_same_thread=False)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.lock = threading.Lock()
        self.ensure_index()

    def ensure_index(self) -> None:
        with self.lock:
            # claim_id, paper_id and section are UNINDEXED: they are filtered
            # on and never scored, which is what `keyword` means hosted.
            self.connection.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS claims USING fts5("
                "claim_id UNINDEXED, paper_id UNINDEXED, section UNINDEXED, "
                "statement, quote, tokenize='porter unicode61')"
            )
            self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> LocalLexicalIndex:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def count(self) -> int:
        with self.lock:
            return int(self.connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0])

    def index(self, claims: list[dict]) -> int:
        """Add or replace claims. Returns how many were written.

        FTS5 has no upsert, so a re-indexed claim is deleted first. Without
        that, re-running the stage would score a claim once per run and the
        duplicates would crowd out other papers.
        """
        if not claims:
            return 0
        rows = [
            (
                str(claim["_id"]),
                str(claim.get("paper_id") or ""),
                str(claim.get("section") or ""),
                str(claim.get("statement") or ""),
                str(claim.get("quote") or ""),
            )
            for claim in claims
        ]
        with self.lock:
            self.connection.executemany(
                "DELETE FROM claims WHERE claim_id = ?", [(row[0],) for row in rows]
            )
            self.connection.executemany(
                "INSERT INTO claims (claim_id, paper_id, section, statement, quote) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )
            self.connection.commit()
        return len(rows)

    def refresh(self) -> None:
        """Nothing to do: a committed write is immediately searchable.

        Named so the caller does not have to know that. OpenSearch needs the
        refresh before a search sees new documents.
        """

    def neighbours(
        self,
        text: str,
        paper_id: str | None,
        limit: int,
        min_score: float = MIN_SCORE,
    ) -> list[dict]:
        """Claims from other papers that share this one's wording."""
        query = match_query(text)
        if not query:
            return []

        # bm25 takes per-column weights in column order, so the statement is
        # weighted above the quote exactly as the hosted query does.
        sql = (
            "SELECT claim_id, paper_id, statement, "
            "-bm25(claims, 0.0, 0.0, 0.0, 2.0, 1.0) AS score "
            "FROM claims WHERE claims MATCH ?"
        )
        params: list[object] = [query]
        if paper_id:
            # A paper agreeing with itself is not a finding.
            sql += " AND paper_id != ?"
            params.append(paper_id)
        sql += " ORDER BY score DESC LIMIT ?"
        params.append(max(limit, 0))

        with self.lock:
            rows = self.connection.execute(sql, params).fetchall()

        return [
            {"claim_id": row[0], "paper_id": row[1], "statement": row[2], "score": float(row[3])}
            for row in rows
            if float(row[3]) >= min_score
        ]
