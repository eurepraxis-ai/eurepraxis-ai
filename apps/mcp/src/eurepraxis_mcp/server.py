"""FastMCP server.

The tools read the corpus the pipeline has already stored, and the four that
propose something call the same workers the CLI runs. None of them invents a
record that fails the citation check those workers apply.
"""

from __future__ import annotations

from typing import Any

from eurepraxis_report.chain import explain as walk
from eurepraxis_report.runs import database, fetch_report
from eurepraxis_report.search import search_lexical, search_remote
from fastmcp import FastMCP

mcp: FastMCP = FastMCP("eurepraxis")


def _db():
    return database()


def _public(doc: dict) -> dict[str, Any]:
    public = {key: value for key, value in doc.items() if key != "_id"}
    public["id"] = doc.get("_id")
    return public


def _docs(cursor) -> list[dict[str, Any]]:
    return [_public(doc) for doc in cursor]


@mcp.tool
async def resolve_paper(reference: str) -> dict[str, Any]:
    """Resolve a DOI or title already in the corpus to its paper record."""
    db = _db()
    found = db.papers.find_one({"doi": reference}) or db.papers.find_one({"title": reference})
    if found is None:
        return {"found": False, "reference": reference}
    return {
        "found": True,
        "id": found.get("_id"),
        "title": found.get("title"),
        "doi": found.get("doi"),
    }


@mcp.tool
async def search_literature(query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Remote literature plus lexical passage search when OpenSearch is configured."""
    remote = search_remote(query, limit)
    lexical = search_lexical(query, limit)
    return (remote + lexical)[:limit]


@mcp.tool
async def retrieve_paper(paper_id: str) -> dict[str, Any]:
    """Return the stored full-text document for a paper, if one was retrieved."""
    found = _db().documents.find_one({"paper_id": paper_id})
    if found is None:
        return {"found": False, "paper_id": paper_id}
    return {
        "found": True,
        "id": found.get("_id"),
        "media_type": found.get("media_type"),
        "bytes": found.get("bytes"),
        "passages": found.get("passages"),
    }


@mcp.tool
async def analyze_paper(paper_id: str) -> dict[str, Any]:
    """Counts of what has been parsed and extracted for one paper."""
    db = _db()
    return {
        "paper_id": paper_id,
        "passages": db.passages.count_documents({"paper_id": paper_id}),
        "claims": db.claims.count_documents({"paper_id": paper_id}),
        "limitations": db.limitations.count_documents({"paper_id": paper_id}),
        "methods": db.methods.count_documents({"paper_id": paper_id}),
    }


@mcp.tool
async def extract_claims(paper_id: str) -> list[dict[str, Any]]:
    """Claims already extracted for a paper, with their quotes."""
    return _docs(
        _db().claims.find({"paper_id": paper_id}, {"statement": 1, "quote": 1, "status": 1})
    )


@mcp.tool
async def find_contradictions(paper_ids: list[str]) -> list[dict[str, Any]]:
    """Stored contradictions whose claims come from the given papers."""
    db = _db()
    claim_ids = [
        claim["_id"] for claim in db.claims.find({"paper_id": {"$in": paper_ids}}, {"_id": 1})
    ]
    return _docs(
        db.relations.find(
            {
                "stance": "contradicts",
                "$or": [{"claim_a": {"$in": claim_ids}}, {"claim_b": {"$in": claim_ids}}],
            }
        )
    )


@mcp.tool
async def identify_gaps(research_id: str) -> list[dict[str, Any]]:
    """Gaps grounded in the papers of one investigation."""
    db = _db()
    run = db.runs.find_one({"_id": research_id}) or {}
    paper_ids = run.get("paper_ids") or []
    query: dict[str, Any] = {"paper_ids": {"$in": paper_ids}} if paper_ids else {}
    return _docs(db.gaps.find(query, {"statement": 1, "status": 1, "would_close_it": 1}))


@mcp.tool
async def find_unsolved_problems(research_id: str) -> list[dict[str, Any]]:
    """Problems formulated from the gaps of one investigation."""
    db = _db()
    run = db.runs.find_one({"_id": research_id}) or {}
    paper_ids = run.get("paper_ids") or []
    query: dict[str, Any] = {"paper_ids": {"$in": paper_ids}} if paper_ids else {}
    return _docs(db.problems.find(query, {"statement": 1, "status": 1, "would_address": 1}))


@mcp.tool
async def analyze_existing_solutions(problem_id: str) -> list[dict[str, Any]]:
    """Solutions already surveyed for one problem, including an explicit none."""
    return _docs(_db().solutions.find({"problem_id": problem_id}))


@mcp.tool
async def generate_hypotheses(problem_id: str) -> list[dict[str, Any]]:
    """Propose falsifiable hypotheses for one stored problem."""
    from eurepraxis_research.hypotheses import HypothesisContext, generate

    db = _db()
    problem = db.problems.find_one({"_id": problem_id})
    if problem is None:
        return []
    solutions = list(db.solutions.find({"problem_id": problem_id}))
    finding = db.findings.find_one({"_id": problem.get("finding_id")}) or {}
    hypotheses = await generate(
        HypothesisContext(
            problem=problem,
            solutions=solutions,
            finding_statement=finding.get("statement"),
        )
    )
    stored = []
    for order, hypothesis in enumerate(hypotheses):
        doc = {
            "_id": f"{problem_id}:hypothesis:{order}",
            "problem_id": problem_id,
            "statement": hypothesis.statement,
            "would_falsify": hypothesis.would_falsify,
            "testable": hypothesis.testable,
            "status": hypothesis.status,
            "derived_from": [problem_id],
            "hypothesised_by": hypothesis.hypothesised_by,
        }
        db.hypotheses.update_one({"_id": doc["_id"]}, {"$set": doc}, upsert=True)
        stored.append(_public(doc))
    return stored


@mcp.tool
async def design_experiment(hypothesis_id: str) -> dict[str, Any]:
    """Design one experiment that cites the hypothesis."""
    from eurepraxis_research.experiments import ExperimentContext, design

    db = _db()
    hypothesis = db.hypotheses.find_one({"_id": hypothesis_id})
    if hypothesis is None:
        return {"found": False, "hypothesis_id": hypothesis_id}
    experiments = await design(ExperimentContext(hypothesis=hypothesis))
    if not experiments:
        return {"found": True, "designed": False, "hypothesis_id": hypothesis_id}
    experiment = experiments[0]
    doc = {
        "_id": f"{hypothesis_id}:experiment:0",
        "hypothesis_id": hypothesis_id,
        "design": experiment.design,
        "expected_outcome": experiment.expected_outcome,
        "status": experiment.status,
        "derived_from": [hypothesis_id],
        "designed_by": experiment.designed_by,
    }
    db.experiments.update_one({"_id": doc["_id"]}, {"$set": doc}, upsert=True)
    return _public(doc)


@mcp.tool
async def generate_report(research_id: str) -> dict[str, Any]:
    """Return the stored report projection."""
    markdown = fetch_report(_db(), research_id)
    if markdown is None:
        return {"found": False, "research_id": research_id}
    return {"found": True, "research_id": research_id, "markdown": markdown}


@mcp.tool
async def explain(node_id: str) -> list[dict[str, Any]]:
    """Traverse the evidence chain backwards from any conclusion to its sources."""
    return walk(_db(), node_id)


if __name__ == "__main__":
    mcp.run()
