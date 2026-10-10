"""The same tests against both stores.

A local store is only useful if a stage behaves the same way on it. So every
test here runs twice — once on SQLite, once on a real MongoDB when one is
reachable — and the Mongo run is what makes the SQLite run mean something.
Without it these would only prove the local store agrees with itself.

Run with a server at MONGODB_URI (`docker compose up -d mongodb`) to get the
comparison. Without one, the Mongo half is skipped and says so.
"""

from __future__ import annotations

import os
import uuid

import pytest
from eurepraxis_store.local import LocalDatabase
from eurepraxis_store.query import UnsupportedQueryError


def _mongo():
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    try:
        from pymongo import MongoClient

        client = MongoClient(uri, serverSelectionTimeoutMS=800)
        client.admin.command("ping")
    except Exception:
        return None
    return client


@pytest.fixture(params=["local", "mongo"])
def db(request, tmp_path):
    if request.param == "local":
        store = LocalDatabase(tmp_path / "store.sqlite3")
        yield store
        store.close()
        return

    client = _mongo()
    if client is None:
        pytest.skip("no MongoDB at MONGODB_URI; the comparison half is skipped")
    name = f"eurepraxis_conformance_{uuid.uuid4().hex[:8]}"
    try:
        yield client[name]
    finally:
        client.drop_database(name)


def test_a_document_comes_back_as_it_went_in(db):
    db.things.insert_one({"_id": "a", "name": "Ada", "tags": ["x", "y"], "n": 3})

    found = db.things.find_one({"_id": "a"})

    assert found["name"] == "Ada"
    assert found["tags"] == ["x", "y"]
    assert found["n"] == 3


def test_a_missing_document_is_none_not_an_error(db):
    assert db.things.find_one({"_id": "nothing"}) is None


def test_equality_and_in_select_the_same_rows(db):
    db.things.insert_many(
        [
            {"_id": "a", "kind": "paper", "year": 2024},
            {"_id": "b", "kind": "paper", "year": 2025},
            {"_id": "c", "kind": "claim", "year": 2025},
        ]
    )

    papers = sorted(d["_id"] for d in db.things.find({"kind": "paper"}))
    picked = sorted(d["_id"] for d in db.things.find({"_id": {"$in": ["a", "c"]}}))
    recent = sorted(d["_id"] for d in db.things.find({"year": {"$gt": 2024}}))

    assert papers == ["a", "b"]
    assert picked == ["a", "c"]
    assert recent == ["b", "c"]


def test_a_scalar_matches_a_member_of_a_list_field(db):
    # How entity_keys and source_ids are queried.
    db.things.insert_one({"_id": "a", "entity_keys": ["hbb", "hydroxyurea"]})

    assert db.things.find_one({"entity_keys": "hbb"})["_id"] == "a"
    assert db.things.find_one({"entity_keys": "nothing"}) is None


def test_exists_separates_a_missing_field_from_a_present_one(db):
    db.things.insert_many([{"_id": "a", "doi": "10.1/x"}, {"_id": "b"}])

    with_doi = [d["_id"] for d in db.things.find({"doi": {"$exists": True}})]
    without = [d["_id"] for d in db.things.find({"doi": {"$exists": False}})]

    assert with_doi == ["a"]
    assert without == ["b"]


def test_a_range_does_not_match_a_missing_field(db):
    # Treating absent as zero would include documents a stage meant to skip.
    db.things.insert_many([{"_id": "a", "score": 5}, {"_id": "b"}])

    assert [d["_id"] for d in db.things.find({"score": {"$gt": 1}})] == ["a"]


def test_or_matches_either_clause(db):
    db.things.insert_many(
        [{"_id": "a", "kind": "paper"}, {"_id": "b", "kind": "claim"}, {"_id": "c", "kind": "gap"}]
    )

    found = sorted(d["_id"] for d in db.things.find({"$or": [{"kind": "paper"}, {"kind": "gap"}]}))

    assert found == ["a", "c"]


def test_set_and_inc_and_unset(db):
    db.things.insert_one({"_id": "a", "n": 1, "gone": True})

    db.things.update_one({"_id": "a"}, {"$set": {"name": "Ada"}})
    db.things.update_one({"_id": "a"}, {"$inc": {"n": 4}})
    db.things.update_one({"_id": "a"}, {"$unset": {"gone": ""}})

    found = db.things.find_one({"_id": "a"})
    assert found["name"] == "Ada"
    assert found["n"] == 5
    assert "gone" not in found


def test_an_upsert_seeds_the_document_from_its_filter(db):
    db.things.update_one({"_id": "new"}, {"$set": {"name": "Ada"}}, upsert=True)

    found = db.things.find_one({"_id": "new"})
    assert found["name"] == "Ada"
    assert found["_id"] == "new"


def test_set_on_insert_applies_only_when_inserting(db):
    db.things.update_one(
        {"_id": "a"}, {"$setOnInsert": {"role": "owner"}, "$set": {"seen": 1}}, upsert=True
    )
    db.things.update_one(
        {"_id": "a"}, {"$setOnInsert": {"role": "member"}, "$set": {"seen": 2}}, upsert=True
    )

    found = db.things.find_one({"_id": "a"})
    assert found["role"] == "owner"
    assert found["seen"] == 2


def test_a_nested_field_is_read_and_written_by_path(db):
    db.things.insert_one({"_id": "a", "meta": {"stage": "parse"}})

    db.things.update_one({"_id": "a"}, {"$set": {"meta.status": "done"}})

    assert db.things.find_one({"meta.stage": "parse"})["meta"]["status"] == "done"


def test_push_appends_to_a_list(db):
    db.things.insert_one({"_id": "a", "stages": []})

    db.things.update_one({"_id": "a"}, {"$push": {"stages": {"name": "ingest"}}})
    db.things.update_one({"_id": "a"}, {"$push": {"stages": {"name": "parse"}}})

    assert [s["name"] for s in db.things.find_one({"_id": "a"})["stages"]] == ["ingest", "parse"]


def test_a_conditional_update_matches_at_most_one_document(db):
    """The pattern the token charge uses: the condition is in the filter, so two
    callers cannot both pass a check against the same balance."""
    db.pools.insert_one({"_id": "p", "allowance": 100, "used": 0})

    first = db.pools.update_one({"_id": "p", "used": {"$lte": 40}}, {"$inc": {"used": 60}})
    second = db.pools.update_one({"_id": "p", "used": {"$lte": 40}}, {"$inc": {"used": 60}})

    assert first.matched_count == 1
    assert second.matched_count == 0
    assert db.pools.find_one({"_id": "p"})["used"] == 60


def test_find_one_and_update_returns_the_document_after(db):
    from pymongo import ReturnDocument

    db.things.insert_one({"_id": "a", "n": 1})

    after = db.things.find_one_and_update(
        {"_id": "a"}, {"$inc": {"n": 1}}, return_document=ReturnDocument.AFTER
    )

    assert after["n"] == 2


def test_find_one_and_delete_takes_the_document_away(db):
    db.things.insert_one({"_id": "a", "n": 1})

    taken = db.things.find_one_and_delete({"_id": "a"})

    assert taken["n"] == 1
    assert db.things.find_one({"_id": "a"}) is None
    assert db.things.find_one_and_delete({"_id": "a"}) is None


def test_counting_and_deleting_many(db):
    db.things.insert_many([{"_id": str(i), "kind": "claim"} for i in range(5)])

    assert db.things.count_documents({"kind": "claim"}) == 5
    assert db.things.count_documents({}) == 5
    db.things.delete_many({"kind": "claim"})
    assert db.things.count_documents({}) == 0


def test_distinct_flattens_list_fields(db):
    db.things.insert_many(
        [{"_id": "a", "tags": ["x", "y"]}, {"_id": "b", "tags": ["y", "z"]}, {"_id": "c"}]
    )

    assert sorted(db.things.distinct("tags")) == ["x", "y", "z"]


def test_sort_and_limit_order_and_cut(db):
    db.things.insert_many([{"_id": "a", "n": 2}, {"_id": "b", "n": 3}, {"_id": "c", "n": 1}])

    ascending = [d["_id"] for d in db.things.find({}).sort("n", 1)]
    top = [d["_id"] for d in db.things.find({}).sort([("n", -1)]).limit(2)]

    assert ascending == ["c", "a", "b"]
    assert top == ["b", "a"]


def test_a_projection_keeps_only_what_was_asked_for(db):
    db.things.insert_one({"_id": "a", "name": "Ada", "body": "long", "n": 1})

    picked = db.things.find_one({"_id": "a"}, {"name": 1})

    assert picked["name"] == "Ada"
    assert "body" not in picked
    assert picked["_id"] == "a"


def test_a_duplicate_id_is_refused_by_name(db):
    # Callers check the exception's class name rather than import it.
    db.things.insert_one({"_id": "a"})

    with pytest.raises(Exception) as refused:  # noqa: B017 - the class differs per backend
        db.things.insert_one({"_id": "a"})

    assert refused.value.__class__.__name__ == "DuplicateKeyError"


def test_a_declared_index_does_not_change_what_is_returned(db):
    db.things.create_index([("kind", 1)])
    db.things.insert_many([{"_id": "a", "kind": "paper"}, {"_id": "b", "kind": "claim"}])

    assert [d["_id"] for d in db.things.find({"kind": "paper"})] == ["a"]


def test_an_id_that_is_not_a_string_still_round_trips(db):
    db.things.insert_one({"_id": 7, "name": "seven"})

    assert db.things.find_one({"_id": 7})["name"] == "seven"


def test_the_local_store_refuses_an_operator_it_does_not_implement(tmp_path):
    """Only the local store can promise this, so it is tested on its own.

    An earlier version of this logic matched every document when handed an
    unknown operator, which made a wrong query look right.
    """
    store = LocalDatabase(tmp_path / "s.sqlite3")
    store.things.insert_one({"_id": "a", "n": 1})

    with pytest.raises(UnsupportedQueryError):
        store.things.find_one({"n": {"$mod": [2, 0]}})
    with pytest.raises(UnsupportedQueryError):
        store.things.update_one({"_id": "a"}, {"$rename": {"n": "m"}})
    store.close()


def test_the_local_store_survives_being_reopened(tmp_path):
    path = tmp_path / "s.sqlite3"
    first = LocalDatabase(path)
    first.things.insert_one({"_id": "a", "name": "Ada"})
    first.close()

    second = LocalDatabase(path)

    assert second.things.find_one({"_id": "a"})["name"] == "Ada"
    assert "things" in second.list_collection_names()
    second.close()
