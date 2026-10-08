"""Literature search beyond Europe PMC.

OpenAlex and Semantic Scholar answer a query with structured records. Elsevier
is used only when an API key is set, because the public API refuses anonymous
calls. OpenSearch, when `OPENSEARCH_URL` is set, is the lexical half of hybrid
retrieval over passages this corpus already holds.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

OPENALEX = "https://api.openalex.org/works"
SEMANTIC_SCHOLAR = "https://api.semanticscholar.org/graph/v1/paper/search"
ELSEVIER = "https://api.elsevier.com/content/search/sciencedirect"


def openalex_works(payload: dict) -> list[dict[str, Any]]:
    """Normalise an OpenAlex works response."""
    records = []
    for work in payload.get("results") or []:
        ids = work.get("ids") or {}
        records.append(
            {
                "title": work.get("display_name") or "",
                "doi": (ids.get("doi") or "").removeprefix("https://doi.org/"),
                "year": work.get("publication_year"),
                "source": "openalex",
                "id": work.get("id"),
            }
        )
    return [record for record in records if record["title"]]


def _semantic_scholar_doi(paper: dict) -> str | None:
    external = paper.get("externalIds")
    if isinstance(external, dict):
        return external.get("DOI")
    return paper.get("doi")


def semantic_scholar_papers(payload: dict) -> list[dict[str, Any]]:
    records = []
    for paper in payload.get("data") or []:
        records.append(
            {
                "title": paper.get("title") or "",
                "doi": _semantic_scholar_doi(paper),
                "year": paper.get("year"),
                "source": "semantic_scholar",
                "id": paper.get("paperId"),
            }
        )
    return [record for record in records if record["title"]]


def elsevier_entries(payload: dict) -> list[dict[str, Any]]:
    """Normalise a ScienceDirect search response."""
    results = (payload.get("search-results") or {}).get("entry") or []
    records = []
    for entry in results:
        records.append(
            {
                "title": entry.get("dc:title") or "",
                "doi": entry.get("prism:doi"),
                "year": (entry.get("prism:coverDate") or "")[:4] or None,
                "source": "sciencedirect",
                "id": entry.get("dc:identifier"),
            }
        )
    return [record for record in records if record["title"]]


def opensearch_body(query: str, limit: int) -> dict[str, Any]:
    """A lexical query over passage text. The index is `passages`."""
    return {
        "size": limit,
        "query": {"match": {"text": {"query": query}}},
    }


def search_remote(query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Query the providers that answer without a corpus of our own."""
    found: list[dict[str, Any]] = []
    timeout = httpx.Timeout(20.0)
    with httpx.Client(timeout=timeout) as client:
        try:
            response = client.get(
                OPENALEX,
                params={"search": query, "per-page": min(limit, 50)},
            )
            response.raise_for_status()
            found.extend(openalex_works(response.json()))
        except httpx.HTTPError:
            pass

        headers = {}
        key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
        if key:
            headers["x-api-key"] = key
        try:
            response = client.get(
                SEMANTIC_SCHOLAR,
                params={
                    "query": query,
                    "limit": min(limit, 50),
                    "fields": "title,year,externalIds",
                },
                headers=headers,
            )
            response.raise_for_status()
            found.extend(semantic_scholar_papers(response.json()))
        except httpx.HTTPError:
            pass

        elsevier = os.getenv("ELSEVIER_API_KEY")
        if elsevier:
            try:
                response = client.get(
                    ELSEVIER,
                    params={"query": query, "count": min(limit, 25)},
                    headers={"X-ELS-APIKey": elsevier, "Accept": "application/json"},
                )
                response.raise_for_status()
                found.extend(elsevier_entries(response.json()))
            except httpx.HTTPError:
                pass
    return found[:limit]


def search_lexical(query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Passages from OpenSearch, when a URL is configured. Otherwise nothing."""
    base = os.getenv("OPENSEARCH_URL")
    if not base:
        return []
    try:
        response = httpx.post(
            f"{base.rstrip('/')}/passages/_search",
            json=opensearch_body(query, limit),
            timeout=20.0,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        return []
    hits = (response.json().get("hits") or {}).get("hits") or []
    return [
        {
            "id": hit.get("_id"),
            "text": (hit.get("_source") or {}).get("text"),
            "paper_id": (hit.get("_source") or {}).get("paper_id"),
            "source": "opensearch",
            "score": hit.get("_score"),
        }
        for hit in hits
    ]
