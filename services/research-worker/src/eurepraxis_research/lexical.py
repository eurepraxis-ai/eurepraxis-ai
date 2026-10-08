"""BM25 retrieval over claims, the lexical half of hybrid search.

Vector search can only reach a claim that has been embedded, and embedding the
corpus costs an API call per claim. BM25 costs nothing per claim and reaches
every one of them, which is why the architecture asks for both: a corpus that
is 10% embedded is 100% searchable lexically.

The two halves answer different questions. Vectors find a claim that means the
same thing in different words; BM25 finds the claim that uses the word. A gene
symbol, a dose, a cohort name — the terms a researcher actually types — are
exactly where lexical search beats embedding.

Talks to OpenSearch over plain HTTP rather than through a client library: the
three calls needed here are a mapping, a bulk body and a query.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

log = logging.getLogger("eurepraxis.lexical")

INDEX = "claims"
TIMEOUT = httpx.Timeout(30.0, connect=5.0)

#: `text` carries the analysed claim; everything else is filtered on, never
#: scored, so those fields are keywords rather than text.
MAPPING: dict[str, Any] = {
    "settings": {"index": {"number_of_shards": 1, "number_of_replicas": 0}},
    "mappings": {
        "properties": {
            "claim_id": {"type": "keyword"},
            "paper_id": {"type": "keyword"},
            "statement": {"type": "text", "analyzer": "english"},
            "quote": {"type": "text", "analyzer": "english"},
            "section": {"type": "keyword"},
        }
    },
}


def base_url() -> str:
    return os.getenv("OPENSEARCH_URL", "http://localhost:9200").rstrip("/")


def available() -> bool:
    """Whether OpenSearch is reachable.

    Checked rather than assumed, so a corpus without it keeps working on
    vectors alone instead of failing.
    """
    try:
        with httpx.Client(timeout=httpx.Timeout(3.0)) as client:
            return client.get(base_url()).status_code == 200
    except httpx.HTTPError:
        return False


def ensure_index(client: httpx.Client) -> None:
    if client.head(f"{base_url()}/{INDEX}").status_code == 200:
        return
    response = client.put(f"{base_url()}/{INDEX}", json=MAPPING)
    if response.status_code not in (200, 201):
        raise RuntimeError(f"could not create index: {response.text[:200]}")


def bulk_body(claims: list[dict]) -> str:
    """The newline-delimited body the bulk API takes.

    The claim id is the document id, so re-indexing a claim replaces it rather
    than adding a second copy.
    """
    lines: list[str] = []
    for claim in claims:
        lines.append(json.dumps({"index": {"_index": INDEX, "_id": claim["_id"]}}))
        lines.append(
            json.dumps(
                {
                    "claim_id": claim["_id"],
                    "paper_id": claim.get("paper_id"),
                    "statement": claim.get("statement", ""),
                    "quote": claim.get("quote", ""),
                    "section": ((claim.get("provenance") or {}).get("location") or {}).get(
                        "section"
                    ),
                }
            )
        )
    return "\n".join(lines) + "\n"


def index(client: httpx.Client, claims: list[dict]) -> int:
    """Index a batch, returning how many were written."""
    if not claims:
        return 0

    response = client.post(
        f"{base_url()}/_bulk",
        content=bulk_body(claims),
        headers={"Content-Type": "application/x-ndjson"},
    )
    response.raise_for_status()
    payload = response.json()

    if payload.get("errors"):
        # A partial failure is reported rather than counted as success: an
        # index quietly missing a tenth of the corpus is worse than a loud one.
        failed = [
            item["index"] for item in payload.get("items", []) if item.get("index", {}).get("error")
        ]
        log.warning("%d of %d documents rejected", len(failed), len(claims))
        return len(claims) - len(failed)

    return len(claims)


def query_body(text: str, exclude_paper: str | None, limit: int) -> dict[str, Any]:
    """A BM25 query over the claim, excluding the paper it came from.

    The statement is weighted above the quote: the quote is the source's own
    wording and matching it rewards papers that happen to share phrasing, while
    the statement is what the claim asserts.
    """
    body: dict[str, Any] = {
        "size": limit,
        "query": {
            "bool": {
                "must": [
                    {
                        "multi_match": {
                            "query": text,
                            "fields": ["statement^2", "quote"],
                            "type": "best_fields",
                        }
                    }
                ]
            }
        },
    }

    if exclude_paper:
        # A paper agreeing with itself is not a finding.
        body["query"]["bool"]["must_not"] = [{"term": {"paper_id": exclude_paper}}]

    return body


#: BM25 scores are unbounded and corpus-relative, so this is a floor rather
#: than a calibrated threshold. It exists because method language — "only
#: articles published in English", "informed consent was obtained" — is
#: formulaic across papers and scores highly against itself while saying
#: nothing. The judge is the real filter; this keeps it from paying to read
#: boilerplate.
MIN_SCORE = 12.0


def neighbours(
    client: httpx.Client,
    text: str,
    paper_id: str | None,
    limit: int,
    min_score: float = MIN_SCORE,
) -> list[dict]:
    """Claims from other papers that share this one's wording."""
    response = client.post(f"{base_url()}/{INDEX}/_search", json=query_body(text, paper_id, limit))
    response.raise_for_status()

    hits = response.json().get("hits", {}).get("hits", [])
    return [
        {
            "claim_id": hit["_source"]["claim_id"],
            "paper_id": hit["_source"].get("paper_id"),
            "statement": hit["_source"].get("statement", ""),
            "score": hit["_score"],
        }
        for hit in hits
        if hit.get("_score", 0) >= min_score
    ]


def client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT)
