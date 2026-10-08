"""Samplers and calibration stay offline."""

from __future__ import annotations

from eurepraxis_evaluation.calibrate import reliability
from eurepraxis_evaluation.sample import DRAW, problems


class _Collection:
    def __init__(self, docs: list[dict]):
        self.docs = docs

    def find(self, query=None, projection=None):
        return list(self.docs)

    def find_one(self, query, projection=None):
        wanted = query.get("_id")
        for doc in self.docs:
            if doc.get("_id") == wanted:
                return doc
        return None


class _Database:
    def __init__(self, **collections: list[dict]):
        for name, docs in collections.items():
            setattr(self, name, _Collection(docs))


def test_problem_sample_shows_the_gap_it_cites():
    db = _Database(
        problems=[
            {
                "_id": "g1:problem:0",
                "gap_id": "g1",
                "statement": "Does the rise last?",
                "would_address": "Duration past a year.",
                "formulated_by": "formulate_problems@0.1.0",
            }
        ],
        gaps=[{"_id": "g1", "statement": "Duration is unestablished."}],
    )

    drawn = problems(db, size=5, seed=1)

    assert len(drawn) == 1
    assert drawn[0].kind == "problem"
    assert "Duration is unestablished." in drawn[0].evidence
    assert drawn[0].produced_by == "formulate_problems@0.1.0"


def test_draw_covers_the_later_chain():
    assert set(DRAW) >= {"problem", "hypothesis", "experiment"}


def test_empty_judgements_leave_confidence_uncalibrated():
    assert reliability([]) == {"calibrated": False, "bins": []}


def test_reliability_bins_group_a_confident_correct_call():
    result = reliability([(0.95, True), (0.15, False)])
    assert result["calibrated"] is True
    assert result["bins"][-1]["count"] == 1
    assert result["bins"][-1]["rate"] == 1
