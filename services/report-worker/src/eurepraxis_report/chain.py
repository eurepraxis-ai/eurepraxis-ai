"""Walk a stored node back to the records it was derived from.

The CLI renders the same walk. This one returns the records, so the API and
the MCP server can answer "why was this proposed?" without shelling out.
"""

from __future__ import annotations

from typing import Any

# Furthest conclusion first. A short id that matches an experiment must not
# be answered with a claim that happens to share the prefix.
_ORDER = (
    "experiments",
    "hypotheses",
    "solutions",
    "problems",
    "gaps",
    "findings",
    "limitations",
    "claims",
)

_STATEMENT = {
    "experiments": "design",
    "hypotheses": "statement",
    "solutions": "statement",
    "problems": "statement",
    "gaps": "statement",
    "findings": "statement",
    "limitations": "statement",
    "claims": "statement",
}


def _one(db, collection: str, node_id: str) -> dict | None:
    exact = db[collection].find_one({"_id": node_id})
    if exact:
        return exact
    # Prefix, only when it is unique. An ambiguous prefix is not a match.
    if not node_id:
        return None
    matches = [
        doc for doc in db[collection].find({}) if str(doc.get("_id", "")).startswith(node_id)
    ]
    if len(matches) == 1:
        return matches[0]
    return None


def resolve(db, node_id: str) -> tuple[str, dict] | None:
    """Find which collection holds `node_id`."""
    for collection in _ORDER:
        found = _one(db, collection, node_id)
        if found:
            return collection, found
    return None


def _node(kind: str, doc: dict) -> dict[str, Any]:
    field = _STATEMENT[kind]
    return {
        "kind": kind[:-1] if kind != "hypotheses" else "hypothesis",
        "id": doc.get("_id"),
        "statement": doc.get(field),
        "status": doc.get("status"),
        "derived_from": list(doc.get("derived_from") or []),
    }


def _kind_name(collection: str) -> str:
    return {
        "experiments": "experiment",
        "hypotheses": "hypothesis",
        "solutions": "solution",
        "problems": "problem",
        "gaps": "gap",
        "findings": "finding",
        "limitations": "limitation",
        "claims": "claim",
    }[collection]


def explain(db, node_id: str) -> list[dict[str, Any]]:
    """Records from `node_id` back to the claims it rests on.

    An unknown id returns an empty list. A missing parent is omitted rather
    than invented; the caller can see the chain stop.
    """
    resolved = resolve(db, node_id)
    if resolved is None:
        return []

    collection, doc = resolved
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()

    while doc is not None and collection is not None:
        identifier = str(doc.get("_id"))
        if identifier in seen:
            break
        seen.add(identifier)
        node = _node(collection, doc)
        node["kind"] = _kind_name(collection)
        chain.append(node)
        collection, doc = _parent(db, collection, doc)

    return chain


def _parent(db, collection: str, doc: dict) -> tuple[str | None, dict | None]:
    """The single record this one cites as its reason."""
    if collection == "gaps":
        limitation_ids = doc.get("limitation_ids") or []
        if limitation_ids:
            limitation = db["limitations"].find_one({"_id": limitation_ids[0]})
            if limitation is not None:
                linked = dict(limitation)
                linked["_finding_id"] = doc.get("finding_id")
                return "limitations", linked
        finding_id = doc.get("finding_id")
        if not finding_id:
            return None, None
        return "findings", db["findings"].find_one({"_id": finding_id})
    if collection == "limitations":
        finding_id = doc.get("_finding_id") or doc.get("finding_id")
        if not finding_id:
            return None, None
        return "findings", db["findings"].find_one({"_id": finding_id})

    link = {
        "experiments": ("hypotheses", "hypothesis_id"),
        "hypotheses": ("problems", "problem_id"),
        "solutions": ("problems", "problem_id"),
        "problems": ("gaps", "gap_id"),
        "findings": ("claims", None),
        "claims": (None, "passage_id"),
    }.get(collection)
    if link is None:
        return None, None
    parent_collection, field = link
    if collection == "findings":
        ids = doc.get("derived_from") or []
        if not ids:
            return None, None
        return "claims", db["claims"].find_one({"_id": ids[0]})
    if parent_collection is None or field is None:
        return None, None
    parent_id = doc.get(field)
    if not parent_id:
        return None, None
    return parent_collection, db[parent_collection].find_one({"_id": parent_id})
