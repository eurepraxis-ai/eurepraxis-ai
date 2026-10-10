"""Claim similarity without a vector database.

Retrieval exists so cross-paper reasoning is affordable: a corpus of a thousand
claims is half a million pairs, and nearest-neighbour search reduces that to
the few thousand worth a model's attention. Hosted, Qdrant does it. Locally
this does, because one person's corpus does not need a search cluster and
asking them to run one to compare their own claims is not a reasonable price.

Brute force, deliberately. A corpus this tier sees is tens of thousands of
claims, and one matrix multiply over 25,000 vectors is milliseconds — faster
than the network hop to a server would be. An approximate index would add a
failure mode and a tuning parameter to save time that is not being spent.

Vectors are stored normalised, so cosine similarity is a dot product and the
scores mean the same thing they do in Qdrant, which is configured for cosine.
"""

from __future__ import annotations

import sqlite3
import struct
import threading
from pathlib import Path
from typing import Any

from eurepraxis_store import data_dir

COLLECTION = "claims"


class DimensionMismatchError(RuntimeError):
    """The index holds vectors of a different width than was configured.

    Refused rather than rebuilt. Re-embedding a corpus costs real money, and
    silently discarding one because a setting changed is not a decision this
    code gets to make.
    """


def _pack(vector: list[float]) -> bytes:
    return struct.pack(f"<{len(vector)}f", *vector)


def _unpack(blob: bytes) -> list[float]:
    return list(struct.unpack(f"<{len(blob) // 4}f", blob))


class LocalVectorIndex:
    """Vectors in the same directory as everything else a local run keeps."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else data_dir() / "vectors.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path), check_same_thread=False)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS vectors ("
            "claim_id TEXT PRIMARY KEY, paper_id TEXT, statement TEXT, "
            "dim INTEGER NOT NULL, vec BLOB NOT NULL)"
        )
        self.connection.execute("CREATE INDEX IF NOT EXISTS ix_vectors_paper ON vectors (paper_id)")
        self.connection.commit()
        self.lock = threading.Lock()
        self._matrix: Any = None
        self._rows: list[tuple[str, str, str]] = []

    # --- lifecycle ------------------------------------------------------

    def close(self) -> None:
        self.connection.close()

    # Qdrant's client is used as a context manager in places.
    def __enter__(self) -> LocalVectorIndex:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def dimensions(self) -> int | None:
        """The width of the vectors already stored, if any."""
        with self.lock:
            row = self.connection.execute("SELECT dim FROM vectors LIMIT 1").fetchone()
        return int(row[0]) if row else None

    async def ensure_collection(self, dimensions: int) -> None:
        existing = self.dimensions()
        if existing is not None and existing != dimensions:
            raise DimensionMismatchError(
                f"the local index holds {existing}-dimensional vectors but {dimensions} "
                f"were configured; set EMBEDDING_DIMENSIONS={existing}, or delete "
                f"{self.path} to re-embed"
            )

    async def count(self) -> int:
        with self.lock:
            return int(self.connection.execute("SELECT COUNT(*) FROM vectors").fetchone()[0])

    # --- writes ---------------------------------------------------------

    async def upsert(self, claims: list[dict], vectors: list[list[float]]) -> None:
        if not claims:
            return
        width = len(vectors[0])
        existing = self.dimensions()
        if existing is not None and existing != width:
            raise DimensionMismatchError(
                f"the local index holds {existing}-dimensional vectors but a "
                f"{width}-dimensional one was offered"
            )

        rows = []
        for claim, vector in zip(claims, vectors, strict=True):
            rows.append(
                (
                    str(claim["_id"]),
                    str(claim.get("paper_id") or ""),
                    str(claim.get("statement") or ""),
                    width,
                    _pack(_normalise(vector)),
                )
            )
        with self.lock:
            self.connection.executemany(
                "INSERT INTO vectors (claim_id, paper_id, statement, dim, vec) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(claim_id) DO UPDATE SET "
                "paper_id = excluded.paper_id, statement = excluded.statement, "
                "dim = excluded.dim, vec = excluded.vec",
                rows,
            )
            self.connection.commit()
            # The cached matrix no longer matches the table.
            self._matrix = None

    async def delete(self, claim_ids: list[str]) -> None:
        with self.lock:
            self.connection.executemany(
                "DELETE FROM vectors WHERE claim_id = ?", [(str(c),) for c in claim_ids]
            )
            self.connection.commit()
            self._matrix = None

    # --- reads ----------------------------------------------------------

    async def vector_for(self, claim_id: str) -> list[float] | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT vec FROM vectors WHERE claim_id = ?", (str(claim_id),)
            ).fetchone()
        return _unpack(row[0]) if row else None

    def _load(self):
        """The whole index as one matrix, built once and reused.

        Held in memory because every query multiplies against all of it. At
        3,072 dimensions a 25,000-claim corpus is about 300MB as float32,
        which is the cost of not running a server.
        """
        import numpy

        if self._matrix is not None:
            return self._matrix
        with self.lock:
            rows = self.connection.execute(
                "SELECT claim_id, paper_id, statement, vec FROM vectors"
            ).fetchall()
        if not rows:
            self._rows = []
            self._matrix = numpy.zeros((0, 0), dtype=numpy.float32)
            return self._matrix

        self._rows = [(r[0], r[1], r[2]) for r in rows]
        self._matrix = numpy.frombuffer(b"".join(r[3] for r in rows), dtype="<f4").reshape(
            len(rows), -1
        )
        return self._matrix

    async def search(
        self,
        vector: list[float],
        limit: int,
        threshold: float = 0.0,
        exclude_paper: str | None = None,
    ) -> list[dict]:
        """The nearest claims, most similar first.

        `exclude_paper` is applied before the limit, not after: a paper
        agreeing with itself is not a finding, and filtering afterwards would
        spend the neighbour budget on candidates that were never eligible.
        """
        import numpy

        matrix = self._load()
        if matrix.size == 0:
            return []

        query = numpy.asarray(_normalise(vector), dtype=numpy.float32)
        if query.shape[0] != matrix.shape[1]:
            raise DimensionMismatchError(
                f"the index holds {matrix.shape[1]}-dimensional vectors but a "
                f"{query.shape[0]}-dimensional query was made"
            )

        scores = matrix @ query
        order = numpy.argsort(-scores)

        found: list[dict] = []
        for index in order:
            claim_id, paper_id, statement = self._rows[int(index)]
            if exclude_paper is not None and paper_id == exclude_paper:
                continue
            score = float(scores[int(index)])
            if threshold and score < threshold:
                # argsort is descending, so nothing after this clears it.
                break
            found.append(
                {
                    "claim_id": claim_id,
                    "paper_id": paper_id,
                    "statement": statement,
                    "score": score,
                }
            )
            if len(found) >= limit:
                break
        return found


def _normalise(vector: list[float]) -> list[float]:
    """Unit length, so a dot product is the cosine.

    A zero vector is left alone rather than divided by zero: it scores 0
    against everything, which is the truthful answer for a claim that carries
    no signal.
    """
    total = sum(value * value for value in vector) ** 0.5
    if total == 0:
        return list(vector)
    return [value / total for value in vector]
