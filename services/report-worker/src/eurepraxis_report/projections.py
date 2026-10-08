"""Read models built from records the pipeline has already stored.

A dashboard, a paper graph and a problem graph are projections: they copy
what is stored into the shape a reader asks for. They do not call a model.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def _all(db, name: str) -> list[dict]:
    return list(db[name].find({}))


def paper_graph(db) -> dict[str, Any]:
    """Papers and the citation edges between those the corpus holds."""
    papers = _all(db, "papers")
    citations = _all(db, "citations")
    return {
        "nodes": [
            {"id": paper.get("_id"), "title": paper.get("title"), "doi": paper.get("doi")}
            for paper in papers
        ],
        "edges": [
            {
                "from": citation.get("citing_paper_id"),
                "to": citation.get("cited_paper_id") or citation.get("identifier"),
                "held": bool(citation.get("cited_paper_id")),
            }
            for citation in citations
        ],
    }


def problem_graph(db) -> dict[str, Any]:
    """Gap to problem to hypothesis to experiment, each edge a stored citation."""
    nodes: list[dict] = []
    edges: list[dict] = []

    for collection, kind, text in (
        ("gaps", "gap", "statement"),
        ("problems", "problem", "statement"),
        ("hypotheses", "hypothesis", "statement"),
        ("experiments", "experiment", "design"),
    ):
        for doc in _all(db, collection):
            nodes.append({"id": doc.get("_id"), "kind": kind, "text": doc.get(text)})

    for problem in _all(db, "problems"):
        if problem.get("gap_id"):
            edges.append({"from": problem["gap_id"], "to": problem["_id"], "rel": "implies"})
    for hypothesis in _all(db, "hypotheses"):
        if hypothesis.get("problem_id"):
            edges.append(
                {"from": hypothesis["problem_id"], "to": hypothesis["_id"], "rel": "proposes"}
            )
    for experiment in _all(db, "experiments"):
        if experiment.get("hypothesis_id"):
            edges.append(
                {"from": experiment["hypothesis_id"], "to": experiment["_id"], "rel": "would_test"}
            )
    return {"nodes": nodes, "edges": edges}


def timeline(db, research_id: str) -> list[dict]:
    """Events recorded for one investigation, oldest first."""
    events = [event for event in _all(db, "events") if event.get("research_id") == research_id]
    events.sort(key=lambda event: str(event.get("timestamp") or ""))
    return [
        {
            "event": event.get("event"),
            "stage": event.get("stage"),
            "status": event.get("status"),
            "detail": event.get("detail"),
            "timestamp": event.get("timestamp"),
        }
        for event in events
    ]


def project(db, research_id: str) -> None:
    """Store the three projections for a finished run."""
    now = datetime.now(UTC)
    db.projections.update_one(
        {"_id": research_id},
        {
            "$set": {
                "paper_graph": paper_graph(db),
                "problem_graph": problem_graph(db),
                "timeline": timeline(db, research_id),
                "projected_at": now,
            }
        },
        upsert=True,
    )
