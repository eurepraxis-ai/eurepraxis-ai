"""Explain walks stored ids. It does not invent a missing parent."""

from __future__ import annotations

from eurepraxis_report.chain import explain


class Collection:
    def __init__(self, docs: list[dict]):
        self.docs = docs

    def find_one(self, query):
        wanted = query.get("_id")
        for doc in self.docs:
            if doc.get("_id") == wanted:
                return doc
        return None

    def find(self, _query=None):
        return list(self.docs)


class Database:
    def __init__(self, **collections: list[dict]):
        self._collections = {name: Collection(docs) for name, docs in collections.items()}

    def __getitem__(self, name: str) -> Collection:
        return self._collections.setdefault(name, Collection([]))


def test_explain_walks_experiment_to_claim():
    db = Database(
        experiments=[
            {
                "_id": "h1:experiment:0",
                "hypothesis_id": "h1",
                "design": "Measure it.",
                "status": "PROPOSAL",
            }
        ],
        hypotheses=[
            {"_id": "h1", "problem_id": "p1", "statement": "It fades.", "status": "HYPOTHESIS"}
        ],
        problems=[
            {"_id": "p1", "gap_id": "g1", "statement": "Does it last?", "status": "INFERENCE"}
        ],
        gaps=[
            {
                "_id": "g1",
                "finding_id": "f1",
                "statement": "Duration is unestablished.",
                "status": "INFERENCE",
            }
        ],
        findings=[
            {
                "_id": "f1",
                "statement": "The drug raises hemoglobin.",
                "derived_from": ["c1"],
                "status": "ESTABLISHED_FINDING",
            }
        ],
        claims=[{"_id": "c1", "statement": "Hemoglobin rose.", "status": "EVIDENCE"}],
    )

    chain = explain(db, "h1:experiment:0")

    assert [node["kind"] for node in chain] == [
        "experiment",
        "hypothesis",
        "problem",
        "gap",
        "finding",
        "claim",
    ]
    assert chain[-1]["statement"] == "Hemoglobin rose."


def test_explain_includes_the_limitation_a_gap_cites():
    db = Database(
        gaps=[
            {
                "_id": "g1",
                "finding_id": "f1",
                "limitation_ids": ["l1"],
                "statement": "Duration is unestablished.",
                "status": "INFERENCE",
            }
        ],
        limitations=[
            {"_id": "l1", "statement": "Follow-up stopped at a year.", "status": "EVIDENCE"}
        ],
        findings=[
            {
                "_id": "f1",
                "statement": "The drug raises hemoglobin.",
                "derived_from": ["c1"],
                "status": "ESTABLISHED_FINDING",
            }
        ],
        claims=[{"_id": "c1", "statement": "Hemoglobin rose.", "status": "EVIDENCE"}],
    )

    chain = explain(db, "g1")

    assert [node["kind"] for node in chain] == ["gap", "limitation", "finding", "claim"]


def test_explain_stops_when_the_parent_is_gone():
    db = Database(
        problems=[
            {
                "_id": "p1",
                "gap_id": "missing",
                "statement": "Does it last?",
                "status": "INFERENCE",
            }
        ],
    )

    chain = explain(db, "p1")

    assert len(chain) == 1
    assert chain[0]["kind"] == "problem"


def test_an_unknown_id_explains_nothing():
    assert explain(Database(), "nope") == []
