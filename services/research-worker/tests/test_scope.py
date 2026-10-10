"""A named run reads its own papers. An omitted run still reads the corpus."""

from pathlib import Path

from eurepraxis_research.scope import paper_ids, paper_query

ROOT = Path(__file__).resolve().parents[3]

STAGE_MODULES = [
    "services/document-worker/src/eurepraxis_document/worker.py",
    "services/research-worker/src/eurepraxis_research/worker.py",
    "services/research-worker/src/eurepraxis_research/methods.py",
    "services/research-worker/src/eurepraxis_research/embed.py",
    "services/research-worker/src/eurepraxis_research/contradictions.py",
    "services/research-worker/src/eurepraxis_research/synthesise.py",
    "services/research-worker/src/eurepraxis_research/limitations.py",
    "services/research-worker/src/eurepraxis_research/identify.py",
    "services/research-worker/src/eurepraxis_research/formulate.py",
    "services/research-worker/src/eurepraxis_research/solutions.py",
    "services/research-worker/src/eurepraxis_research/hypotheses.py",
    "services/research-worker/src/eurepraxis_research/experiments.py",
]


class _Runs:
    def __init__(self, document):
        self.document = document

    def find_one(self, _query, _projection):
        return self.document


class _Db:
    def __init__(self, document):
        self.runs = _Runs(document)


def test_an_omitted_run_adds_no_filter():
    assert paper_ids(_Db(None), None) is None
    assert paper_query(None) == {}
    assert paper_query(None, "paper_ids") == {}


def test_a_run_names_only_its_papers():
    assert paper_ids(_Db({"paper_ids": ["p1", 2]}), "run-1") == ["p1", "2"]
    assert paper_query(["p1"]) == {"paper_id": {"$in": ["p1"]}}
    assert paper_query(["p1"], "paper_ids") == {"paper_ids": {"$in": ["p1"]}}


def test_a_missing_run_matches_nothing():
    assert paper_ids(_Db(None), "run-missing") == []
    assert paper_ids(_Db({}), "run-empty") == []
    assert paper_query([]) == {"paper_id": {"$in": []}}


def test_every_pipeline_stage_accepts_a_run_id():
    for relative in STAGE_MODULES:
        text = (ROOT / relative).read_text()
        assert "--run-id" in text, relative
