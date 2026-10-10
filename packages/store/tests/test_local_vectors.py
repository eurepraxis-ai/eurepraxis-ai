"""The local vector index, and whether it agrees with Qdrant.

The ordering tests run against both backends when a Qdrant is reachable,
because "nearest" has to mean the same thing in both tiers or a local run
reasons over different candidates than a hosted one. Qdrant is configured for
cosine and this stores normalised vectors, so the scores are comparable, not
merely the order.
"""

from __future__ import annotations

import asyncio
import os

import pytest
from eurepraxis_store.vectors import DimensionMismatchError, LocalVectorIndex


def _claim(identifier: str, paper: str, statement: str = "a claim") -> dict:
    return {"_id": identifier, "paper_id": paper, "statement": statement}


@pytest.fixture
def index(tmp_path):
    store = LocalVectorIndex(tmp_path / "vectors.sqlite3")
    yield store
    store.close()


def test_a_claim_comes_back_with_the_vector_it_went_in_with(index):
    asyncio.run(index.upsert([_claim("c1", "p1")], [[1.0, 0.0, 0.0]]))

    found = asyncio.run(index.vector_for("c1"))

    # Stored normalised, so a unit vector is unchanged.
    assert found == pytest.approx([1.0, 0.0, 0.0])
    assert asyncio.run(index.vector_for("missing")) is None


def test_a_vector_is_normalised_so_scores_are_cosines(index):
    # Length carries no meaning for similarity, and leaving it in would make
    # a long vector beat a closer short one.
    asyncio.run(index.upsert([_claim("c1", "p1")], [[3.0, 4.0]]))

    assert asyncio.run(index.vector_for("c1")) == pytest.approx([0.6, 0.8])


def test_search_orders_by_similarity(index):
    asyncio.run(
        index.upsert(
            [_claim("near", "p1"), _claim("middle", "p2"), _claim("far", "p3")],
            [[1.0, 0.0], [0.7071, 0.7071], [0.0, 1.0]],
        )
    )

    hits = asyncio.run(index.search([1.0, 0.0], limit=3))

    assert [h["claim_id"] for h in hits] == ["near", "middle", "far"]
    assert hits[0]["score"] == pytest.approx(1.0, abs=1e-4)
    assert hits[2]["score"] == pytest.approx(0.0, abs=1e-4)


def test_a_threshold_cuts_the_tail(index):
    asyncio.run(
        index.upsert(
            [_claim("near", "p1"), _claim("far", "p2")],
            [[1.0, 0.0], [0.0, 1.0]],
        )
    )

    hits = asyncio.run(index.search([1.0, 0.0], limit=10, threshold=0.5))

    assert [h["claim_id"] for h in hits] == ["near"]


def test_the_source_paper_is_excluded_before_the_limit_not_after(index):
    """A paper agreeing with itself is not a finding.

    The exclusion has to happen inside the search: with a limit of one and the
    nearest claim from the same paper, filtering afterwards returns nothing
    while there was an eligible neighbour available.
    """
    asyncio.run(
        index.upsert(
            [_claim("same", "p1"), _claim("other", "p2")],
            [[1.0, 0.0], [0.99, 0.141]],
        )
    )

    hits = asyncio.run(index.search([1.0, 0.0], limit=1, exclude_paper="p1"))

    assert [h["claim_id"] for h in hits] == ["other"]


def test_re_embedding_a_claim_replaces_it_rather_than_duplicating(index):
    asyncio.run(index.upsert([_claim("c1", "p1", "first")], [[1.0, 0.0]]))
    asyncio.run(index.upsert([_claim("c1", "p1", "second")], [[0.0, 1.0]]))

    assert asyncio.run(index.count()) == 1
    assert asyncio.run(index.vector_for("c1")) == pytest.approx([0.0, 1.0])
    assert asyncio.run(index.search([0.0, 1.0], limit=1))[0]["statement"] == "second"


def test_a_search_after_a_write_sees_the_write(index):
    """The matrix is cached, so a stale cache would hide a just-embedded claim
    from the stage that embedded it."""
    asyncio.run(index.upsert([_claim("c1", "p1")], [[1.0, 0.0]]))
    assert len(asyncio.run(index.search([1.0, 0.0], limit=10))) == 1

    asyncio.run(index.upsert([_claim("c2", "p2")], [[0.9, 0.1]]))

    assert len(asyncio.run(index.search([1.0, 0.0], limit=10))) == 2


def test_a_width_change_is_refused_rather_than_rebuilt(index):
    """Re-embedding a corpus costs money. Discarding one because a setting
    changed is not a decision this code gets to make."""
    asyncio.run(index.upsert([_claim("c1", "p1")], [[1.0, 0.0]]))

    with pytest.raises(DimensionMismatchError):
        asyncio.run(index.ensure_collection(3))
    with pytest.raises(DimensionMismatchError):
        asyncio.run(index.upsert([_claim("c2", "p2")], [[1.0, 0.0, 0.0]]))
    with pytest.raises(DimensionMismatchError):
        asyncio.run(index.search([1.0, 0.0, 0.0], limit=1))

    # The original is still there.
    assert asyncio.run(index.count()) == 1


def test_an_empty_index_answers_with_nothing(index):
    asyncio.run(index.ensure_collection(768))

    assert asyncio.run(index.search([1.0, 0.0], limit=5)) == []
    assert asyncio.run(index.count()) == 0


def test_a_zero_vector_scores_zero_rather_than_dividing_by_zero(index):
    asyncio.run(index.upsert([_claim("c1", "p1")], [[0.0, 0.0]]))

    hits = asyncio.run(index.search([1.0, 0.0], limit=1))

    assert hits[0]["score"] == pytest.approx(0.0)


def test_deleting_removes_a_claim_from_later_searches(index):
    asyncio.run(index.upsert([_claim("c1", "p1"), _claim("c2", "p2")], [[1.0, 0.0], [0.0, 1.0]]))

    asyncio.run(index.delete(["c1"]))

    assert [h["claim_id"] for h in asyncio.run(index.search([1.0, 0.0], limit=5))] == ["c2"]


def test_the_index_survives_being_reopened(tmp_path):
    path = tmp_path / "vectors.sqlite3"
    first = LocalVectorIndex(path)
    asyncio.run(first.upsert([_claim("c1", "p1")], [[1.0, 0.0]]))
    first.close()

    second = LocalVectorIndex(path)

    assert asyncio.run(second.vector_for("c1")) == pytest.approx([1.0, 0.0])
    second.close()


def _qdrant():
    try:
        from qdrant_client import AsyncQdrantClient

        client = AsyncQdrantClient(url=os.getenv("QDRANT_URL", "http://localhost:6333"), timeout=2)
        asyncio.run(client.get_collections())
    except Exception:
        return None
    return client


def test_the_two_backends_rank_the_same_claims_the_same_way(tmp_path):
    """Same vectors, same query, same order and comparable scores.

    Without this, "nearest" could quietly mean something different in each
    tier, and a local run would reason over different candidates than a
    hosted one from identical input.
    """
    client = _qdrant()
    if client is None:
        pytest.skip("no Qdrant at QDRANT_URL; the comparison is skipped")

    import uuid as _uuid

    from qdrant_client import models

    claims = [_claim("a", "p1"), _claim("b", "p2"), _claim("c", "p3")]
    vectors = [[1.0, 0.0, 0.0], [0.6, 0.8, 0.0], [0.0, 0.0, 1.0]]
    query = [0.9, 0.436, 0.0]

    local = LocalVectorIndex(tmp_path / "v.sqlite3")
    asyncio.run(local.upsert(claims, vectors))
    mine = asyncio.run(local.search(query, limit=3))
    local.close()

    name = f"parity_{_uuid.uuid4().hex[:8]}"

    async def theirs():
        await client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(size=3, distance=models.Distance.COSINE),
        )
        try:
            await client.upsert(
                collection_name=name,
                points=[
                    models.PointStruct(
                        id=str(_uuid.uuid5(_uuid.NAMESPACE_URL, c["_id"])),
                        vector=v,
                        payload={"claim_id": c["_id"]},
                    )
                    for c, v in zip(claims, vectors, strict=True)
                ],
            )
            found = await client.query_points(
                collection_name=name, query=query, limit=3, with_payload=True
            )
            return [(p.payload["claim_id"], p.score) for p in found.points]
        finally:
            await client.delete_collection(collection_name=name)

    hosted = asyncio.run(theirs())

    assert [h["claim_id"] for h in mine] == [c for c, _ in hosted]
    for got, (_, expected) in zip(mine, hosted, strict=True):
        assert got["score"] == pytest.approx(expected, abs=1e-5)
