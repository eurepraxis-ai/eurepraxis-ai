"""Claim similarity, from Qdrant or from a local index.

Retrieval exists here to make cross-paper reasoning affordable. A corpus of a
thousand claims is half a million pairs; nearest-neighbour search reduces that
to the few thousand worth a model's attention.

Hosted runs use Qdrant. A local run uses `eurepraxis_store.vectors`, which
brute-forces the same cosine search over a SQLite file, because one person's
corpus does not need a search cluster.

Every function here takes the client as its first argument and dispatches on
its type, so a caller does not have to know which tier it is in.
"""

from __future__ import annotations

import os
import uuid

from eurepraxis_store import local as local_run
from eurepraxis_store.vectors import LocalVectorIndex
from qdrant_client import AsyncQdrantClient, models

COLLECTION = "claims"


def client() -> AsyncQdrantClient | LocalVectorIndex:
    if local_run():
        return LocalVectorIndex()
    return AsyncQdrantClient(url=os.getenv("QDRANT_URL", "http://localhost:6333"))


def point_id(claim_id: str) -> str:
    """Qdrant ids must be a UUID or an integer, and claim ids are neither.

    Derived rather than random, so re-embedding a claim replaces its point
    instead of creating a duplicate.
    """
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"eurepraxis:claim:{claim_id}"))


async def ensure_collection(qdrant, dimensions: int) -> None:
    """Create the collection if absent, and refuse a dimension mismatch.

    Vector size is fixed per collection. Silently writing 768-dimensional
    vectors into a 3072-dimensional collection is not possible, but silently
    *recreating* it would discard every embedding already paid for.
    """
    if isinstance(qdrant, LocalVectorIndex):
        await qdrant.ensure_collection(dimensions)
        return

    if await qdrant.collection_exists(COLLECTION):
        info = await qdrant.get_collection(COLLECTION)
        existing = info.config.params.vectors.size
        if existing != dimensions:
            raise RuntimeError(
                f"collection '{COLLECTION}' holds {existing}-dimensional vectors but "
                f"{dimensions} were configured; set EMBEDDING_DIMENSIONS={existing} "
                f"or delete the collection to re-embed"
            )
        return

    await qdrant.create_collection(
        collection_name=COLLECTION,
        vectors_config=models.VectorParams(
            size=dimensions,
            distance=models.Distance.COSINE,
        ),
    )


async def upsert(
    qdrant,
    claims: list[dict],
    vectors: list[list[float]],
) -> None:
    if isinstance(qdrant, LocalVectorIndex):
        await qdrant.upsert(claims, vectors)
        return

    await qdrant.upsert(
        collection_name=COLLECTION,
        points=[
            models.PointStruct(
                id=point_id(claim["_id"]),
                vector=vector,
                payload={
                    "claim_id": claim["_id"],
                    "paper_id": claim["paper_id"],
                    "statement": claim["statement"],
                },
            )
            for claim, vector in zip(claims, vectors, strict=True)
        ],
    )


async def neighbours(
    qdrant,
    vector: list[float],
    paper_id: str,
    limit: int,
    threshold: float,
) -> list[dict]:
    """Nearest claims from *other* papers.

    A paper agreeing with itself is not a finding. Excluding the source paper
    in the query rather than filtering afterwards means the neighbour budget is
    spent entirely on candidates that could actually be interesting.
    """
    if isinstance(qdrant, LocalVectorIndex):
        return await qdrant.search(vector, limit, threshold, exclude_paper=paper_id)

    results = await qdrant.query_points(
        collection_name=COLLECTION,
        query=vector,
        limit=limit,
        score_threshold=threshold,
        query_filter=models.Filter(
            must_not=[
                models.FieldCondition(key="paper_id", match=models.MatchValue(value=paper_id))
            ]
        ),
        with_payload=True,
    )

    return [{**point.payload, "score": point.score} for point in results.points if point.payload]


async def vector_for(qdrant, claim_id: str) -> list[float] | None:
    """The stored vector for one claim.

    Named rather than left to the caller: `contradictions` reached into
    `qdrant.retrieve` directly, which worked only because there was one
    backend. Both can answer this question; only one knows what a point is.
    """
    if isinstance(qdrant, LocalVectorIndex):
        return await qdrant.vector_for(claim_id)

    points = await qdrant.retrieve(
        collection_name=COLLECTION,
        ids=[point_id(claim_id)],
        with_vectors=True,
    )
    return points[0].vector if points else None


async def search(
    qdrant,
    vector: list[float],
    limit: int,
    threshold: float = 0.0,
) -> list[dict]:
    """Nearest claims anywhere in the corpus.

    Unlike `neighbours`, this excludes nothing. Asking what the literature
    already records about a problem is a question about the whole corpus: the
    answer frequently sits in a paper that had no part in raising the problem,
    and that is the point of having a corpus rather than a reading list.
    """
    if isinstance(qdrant, LocalVectorIndex):
        return await qdrant.search(vector, limit, threshold)

    results = await qdrant.query_points(
        collection_name=COLLECTION,
        query=vector,
        limit=limit,
        score_threshold=threshold or None,
        with_payload=True,
    )

    return [{**point.payload, "score": point.score} for point in results.points if point.payload]
