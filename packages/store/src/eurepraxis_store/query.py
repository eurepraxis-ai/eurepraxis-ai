"""Matching and updating documents, in the subset this codebase uses.

Not a MongoDB implementation. It is the operators the stages actually call —
counted from the source rather than guessed — and it raises on anything else.

That last part is the important one. An earlier version of this logic lived in
the test suite and silently matched every document when handed an operator it
did not implement, which made a query look correct while it would have returned
the wrong rows against a real server. Refusing is how the gap gets found.
"""

from __future__ import annotations

import re
from typing import Any

MATCH_OPERATORS = ("$in", "$nin", "$ne", "$gt", "$gte", "$lt", "$lte", "$exists", "$regex")
UPDATE_OPERATORS = ("$set", "$unset", "$inc", "$push", "$setOnInsert", "$addToSet")


class UnsupportedQueryError(NotImplementedError):
    """A query this store does not implement.

    Raised rather than approximated: a store that quietly ignores part of a
    filter answers with documents the caller did not ask for.
    """


def _value(document: dict[str, Any], path: str) -> Any:
    """Read a field, following dots into nested documents."""
    current: Any = document
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _compare(value: Any, operator: str, wanted: Any) -> bool:
    if operator == "$in":
        return any(value == item for item in wanted) or (
            isinstance(value, list) and any(item in value for item in wanted)
        )
    if operator == "$nin":
        return not any(value == item for item in wanted)
    if operator == "$ne":
        return value != wanted
    if operator == "$exists":
        return (value is not None) == bool(wanted)
    if operator == "$regex":
        if value is None:
            return False
        return re.search(str(wanted), str(value)) is not None
    if value is None:
        # Mongo does not order null against a number, so a range never matches
        # a missing field. Treating it as 0 would quietly include documents the
        # stage meant to skip.
        return False
    try:
        if operator == "$gt":
            return value > wanted
        if operator == "$gte":
            return value >= wanted
        if operator == "$lt":
            return value < wanted
        if operator == "$lte":
            return value <= wanted
    except TypeError:
        return False
    raise UnsupportedQueryError(f"operator {operator}")


def matches(document: dict[str, Any], query: dict[str, Any] | None) -> bool:
    """Whether one document satisfies a filter."""
    if not query:
        return True

    for key, expected in query.items():
        if key == "$or":
            if not any(matches(document, clause) for clause in expected):
                return False
            continue
        if key == "$and":
            if not all(matches(document, clause) for clause in expected):
                return False
            continue
        if key.startswith("$"):
            raise UnsupportedQueryError(f"top-level operator {key}")

        value = _value(document, key)
        if isinstance(expected, dict) and any(k.startswith("$") for k in expected):
            for operator, wanted in expected.items():
                if operator == "$options":
                    # Consumed with $regex; on its own it constrains nothing.
                    continue
                if operator not in MATCH_OPERATORS:
                    raise UnsupportedQueryError(f"operator {operator}")
                if not _compare(value, operator, wanted):
                    return False
            continue

        # A scalar matches a list field if it is one of its members, which is
        # how `entity_keys` and `source_ids` are queried.
        if isinstance(value, list) and not isinstance(expected, list):
            if expected not in value:
                return False
            continue
        if value != expected:
            return False
    return True


def apply_update(document: dict[str, Any], update: dict[str, Any], *, inserting: bool) -> None:
    """Apply an update document in place."""
    for operator in update:
        if operator not in UPDATE_OPERATORS:
            raise UnsupportedQueryError(f"update operator {operator}")

    for key, value in update.get("$set", {}).items():
        _assign(document, key, value)
    for key in update.get("$unset", {}):
        _remove(document, key)
    for key, value in update.get("$inc", {}).items():
        _assign(document, key, (_value(document, key) or 0) + value)
    for key, value in update.get("$push", {}).items():
        existing = _value(document, key)
        _assign(document, key, [*(existing or []), value])
    for key, value in update.get("$addToSet", {}).items():
        existing = list(_value(document, key) or [])
        if value not in existing:
            existing.append(value)
        _assign(document, key, existing)
    if inserting:
        for key, value in update.get("$setOnInsert", {}).items():
            _assign(document, key, value)


def _assign(document: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    current = document
    for part in parts[:-1]:
        nested = current.get(part)
        if not isinstance(nested, dict):
            nested = {}
            current[part] = nested
        current = nested
    current[parts[-1]] = value


def _remove(document: dict[str, Any], path: str) -> None:
    parts = path.split(".")
    current = document
    for part in parts[:-1]:
        nested = current.get(part)
        if not isinstance(nested, dict):
            return
        current = nested
    current.pop(parts[-1], None)


def seed_from(query: dict[str, Any] | None) -> dict[str, Any]:
    """The document an upsert starts from.

    Mongo seeds an upserted document with the filter's equality fields, so a
    `{"_id": x}` filter produces a document with that id. Operator clauses
    describe a range rather than a value and seed nothing.
    """
    seed: dict[str, Any] = {}
    for key, expected in (query or {}).items():
        if key.startswith("$"):
            continue
        if isinstance(expected, dict) and any(k.startswith("$") for k in expected):
            continue
        _assign(seed, key, expected)
    return seed


def project(document: dict[str, Any], projection: dict[str, Any] | None) -> dict[str, Any]:
    """Apply an inclusion or exclusion projection."""
    if not projection:
        return document

    included = {k: v for k, v in projection.items() if v and k != "_id"}
    excluded = [k for k, v in projection.items() if not v and k != "_id"]

    if included:
        picked: dict[str, Any] = {}
        for key in included:
            value = _value(document, key)
            if value is not None:
                _assign(picked, key, value)
        if projection.get("_id", 1):
            picked["_id"] = document.get("_id")
        return picked

    picked = {k: v for k, v in document.items() if k not in excluded}
    if "_id" in projection and not projection["_id"]:
        picked.pop("_id", None)
    return picked


def sort_key(fields: list[tuple[str, int]]):
    """A sort comparator for the (field, direction) pairs Mongo takes."""

    class Ordering:
        def __init__(self, document: dict[str, Any]) -> None:
            self.document = document

        def __lt__(self, other: Ordering) -> bool:
            for field, direction in fields:
                mine, theirs = _value(self.document, field), _value(other.document, field)
                if mine == theirs:
                    continue
                # Missing sorts first ascending, as Mongo orders null lowest.
                if mine is None:
                    return direction > 0
                if theirs is None:
                    return direction < 0
                try:
                    return (mine < theirs) if direction > 0 else (theirs < mine)
                except TypeError:
                    return str(mine) < str(theirs)
            return False

    return Ordering
