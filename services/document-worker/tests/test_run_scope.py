"""Parsing a named run reads that run's documents and leaves the rest."""

from eurepraxis_document.worker import document_query, papers_for_run


class _Runs:
    def __init__(self, document):
        self.document = document

    def find_one(self, _query, _projection):
        return self.document


class _Db:
    def __init__(self, document):
        self.runs = _Runs(document)


def test_an_omitted_run_parses_whatever_is_still_unparsed():
    assert papers_for_run(_Db(None), None) is None
    assert document_query(False, None) == {"passages": None}
    assert document_query(True, None) == {}


def test_a_run_parses_only_its_papers():
    assert papers_for_run(_Db({"paper_ids": ["p1"]}), "run-1") == ["p1"]
    assert document_query(False, ["p1"]) == {"passages": None, "paper_id": {"$in": ["p1"]}}
    assert document_query(True, ["p1"]) == {"paper_id": {"$in": ["p1"]}}


def test_a_missing_run_parses_nothing():
    assert papers_for_run(_Db(None), "run-missing") == []
    assert document_query(False, []) == {"passages": None, "paper_id": {"$in": []}}
