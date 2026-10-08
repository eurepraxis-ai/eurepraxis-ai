"""Projections copy stored records. They do not add edges the records lack."""

from __future__ import annotations

from eurepraxis_report.projections import paper_graph, problem_graph, timeline


class Collection:
    def __init__(self, docs):
        self.docs = docs

    def find(self, _query=None):
        return list(self.docs)


class Database:
    def __init__(self, **collections):
        self._collections = {name: Collection(docs) for name, docs in collections.items()}

    def __getitem__(self, name):
        return self._collections.setdefault(name, Collection([]))


def test_paper_graph_keeps_a_citation_the_corpus_does_not_hold():
    graph = paper_graph(
        Database(
            papers=[{"_id": "a", "title": "One", "doi": "10.1/a"}],
            citations=[{"citing_paper_id": "a", "identifier": "10.1/missing"}],
        )
    )

    assert graph["nodes"] == [{"id": "a", "title": "One", "doi": "10.1/a"}]
    assert graph["edges"] == [{"from": "a", "to": "10.1/missing", "held": False}]


def test_problem_graph_links_what_each_record_cites():
    graph = problem_graph(
        Database(
            gaps=[{"_id": "g1", "statement": "Unestablished."}],
            problems=[{"_id": "p1", "gap_id": "g1", "statement": "Does it last?"}],
            hypotheses=[{"_id": "h1", "problem_id": "p1", "statement": "It fades."}],
            experiments=[{"_id": "e1", "hypothesis_id": "h1", "design": "Measure it."}],
        )
    )

    relations = {(edge["from"], edge["to"], edge["rel"]) for edge in graph["edges"]}
    assert ("g1", "p1", "implies") in relations
    assert ("p1", "h1", "proposes") in relations
    assert ("h1", "e1", "would_test") in relations


def test_timeline_is_only_the_requested_run_oldest_first():
    events = timeline(
        Database(
            events=[
                {"research_id": "run-b", "event": "Other", "timestamp": "1"},
                {
                    "research_id": "run-a",
                    "event": "ReportGenerated",
                    "timestamp": "2",
                    "stage": "report",
                    "status": "done",
                },
                {
                    "research_id": "run-a",
                    "event": "DocumentRetrieved",
                    "timestamp": "1",
                    "stage": "ingest",
                    "status": "done",
                },
            ]
        ),
        "run-a",
    )

    assert [event["event"] for event in events] == ["DocumentRetrieved", "ReportGenerated"]
