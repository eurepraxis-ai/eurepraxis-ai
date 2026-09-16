"""FastMCP server.

Exposes *meaningful research operations*, not 50 low-level HTTP calls, so the
agent reasons about the research process rather than orchestrating plumbing.
See docs/ARCHITECTURE.md section 7.
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

mcp: FastMCP = FastMCP("eurepraxis")


@mcp.tool
async def resolve_paper(reference: str) -> dict[str, Any]:
    """Resolve a DOI, PMID, title or URL to a normalized paper record."""
    raise NotImplementedError


@mcp.tool
async def search_literature(query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Hybrid retrieval: lexical, vector, metadata filters and citation graph."""
    raise NotImplementedError


@mcp.tool
async def retrieve_paper(paper_id: str) -> dict[str, Any]:
    """Fetch full text and store the document artifact."""
    raise NotImplementedError


@mcp.tool
async def analyze_paper(paper_id: str) -> dict[str, Any]:
    """Parse to passages and extract claims, methods, findings and limitations."""
    raise NotImplementedError


@mcp.tool
async def extract_claims(paper_id: str) -> list[dict[str, Any]]:
    """Extract claims with passage-level provenance."""
    raise NotImplementedError


@mcp.tool
async def find_contradictions(paper_ids: list[str]) -> list[dict[str, Any]]:
    """Find claims across papers that contradict or qualify one another."""
    raise NotImplementedError


@mcp.tool
async def identify_gaps(research_id: str) -> list[dict[str, Any]]:
    """Identify what the literature does not yet establish."""
    raise NotImplementedError


@mcp.tool
async def find_unsolved_problems(research_id: str) -> list[dict[str, Any]]:
    """Derive unresolved problems from identified gaps."""
    raise NotImplementedError


@mcp.tool
async def analyze_existing_solutions(problem_id: str) -> list[dict[str, Any]]:
    """Survey existing solutions and their unresolved limitations."""
    raise NotImplementedError


@mcp.tool
async def generate_hypotheses(problem_id: str) -> list[dict[str, Any]]:
    """Propose testable, falsifiable hypotheses for a problem."""
    raise NotImplementedError


@mcp.tool
async def design_experiment(hypothesis_id: str) -> dict[str, Any]:
    """Design an experiment that would test a hypothesis."""
    raise NotImplementedError


@mcp.tool
async def generate_report(research_id: str) -> dict[str, Any]:
    """Render the ResearchReport projection, with epistemic labels intact."""
    raise NotImplementedError


@mcp.tool
async def explain(node_id: str) -> list[dict[str, Any]]:
    """Traverse the evidence chain backwards from any conclusion to its sources.

    This is the operation that answers "Why did Eurepraxis propose this?".
    """
    raise NotImplementedError


if __name__ == "__main__":
    mcp.run()
