"""A document store in one SQLite file.

The hosted deployment runs MongoDB. The Bench tier runs on the customer's own
machine, where asking them to operate a database server to read their own
papers is not a reasonable price for free software. This is the same document
model in a file they can copy, back up and delete.

The shape is deliberately narrow: one table per collection, `_id` as the
primary key and the document as JSON. Equality and `$in` are pushed into SQL so
a declared index is used; everything else is filtered in Python over the rows
that survive. That is slower than a real engine and fast enough for one
person's corpus, which is the only thing it has to be.

`create_index` becomes a SQLite index over `json_extract`, so the indexes the
stages already declare are the ones that get built. Nothing new has to be
written to make the hot paths indexed.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

from eurepraxis_store.query import (
    UnsupportedQueryError,
    apply_update,
    matches,
    project,
    seed_from,
    sort_key,
)


def _identifier(name: str) -> str:
    """A table name that cannot carry SQL.

    Collection names are internal, but they are interpolated into DDL, and a
    store should not be the place where that assumption is first tested.
    """
    if not name or not all(c.isalnum() or c == "_" for c in name):
        raise ValueError(f"unusable collection name: {name!r}")
    return name


class LocalCollection:
    def __init__(self, database: LocalDatabase, name: str) -> None:
        self.database = database
        self.name = _identifier(name)
        self._ready = False

    # --- plumbing -------------------------------------------------------

    def _ensure(self) -> None:
        if self._ready:
            return
        with self.database.lock:
            self.database.connection.execute(
                f'CREATE TABLE IF NOT EXISTS "{self.name}" '
                "(_id TEXT PRIMARY KEY, doc TEXT NOT NULL)"
            )
            self.database.connection.commit()
        self._ready = True

    def _rows(self, query: dict[str, Any] | None) -> list[dict[str, Any]]:
        self._ensure()
        sql, params = self._pushdown(query)
        with self.database.lock:
            cursor = self.database.connection.execute(sql, params)
            raw = cursor.fetchall()
        found = []
        for row in raw:
            document = json.loads(row[0])
            if matches(document, query):
                found.append(document)
        return found

    def _pushdown(self, query: dict[str, Any] | None) -> tuple[str, list[Any]]:
        """Narrow the scan in SQL, and leave the meaning of the filter to Python.

        The rule this must never break: a pushed-down clause may only remove
        rows that `matches` would also reject. `matches` is the single
        definition of what a filter means, and SQL here is an optimisation
        underneath it.

        That is why equality is not a plain `=`. A scalar matches a list field
        if it is one of its members — how `entity_keys` and `source_ids` are
        queried — and `json_extract` returns the whole array, so `= ?` dropped
        exactly those rows before Python ever saw them. `json_each` covers a
        scalar, an array and a missing field alike, so the disjunction is
        correct for all three; the `json_extract` branch is kept because it is
        the one a declared index can serve.
        """
        base = f'SELECT doc FROM "{self.name}"'
        if not query:
            return base, []

        clauses: list[str] = []
        params: list[Any] = []
        for key, expected in query.items():
            if key.startswith("$") or "." in key:
                continue
            if key == "_id" and isinstance(expected, str):
                # The primary key, and never a list.
                clauses.append("_id = ?")
                params.append(expected)
            elif isinstance(expected, str | int | float | bool):
                clauses.append(
                    f"(json_extract(doc, '$.{key}') = ? OR EXISTS "
                    f"(SELECT 1 FROM json_each(doc, '$.{key}') WHERE value = ?))"
                )
                params.extend([expected, expected])
            elif isinstance(expected, dict) and list(expected) == ["$in"]:
                values = [v for v in expected["$in"] if isinstance(v, str | int | float | bool)]
                if len(values) != len(expected["$in"]) or not values:
                    continue
                holes = ",".join("?" * len(values))
                if key == "_id":
                    clauses.append(f"_id IN ({holes})")
                    params.extend(values)
                else:
                    clauses.append(
                        f"(json_extract(doc, '$.{key}') IN ({holes}) OR EXISTS "
                        f"(SELECT 1 FROM json_each(doc, '$.{key}') WHERE value IN ({holes})))"
                    )
                    params.extend([*values, *values])
        if not clauses:
            return base, []
        return f"{base} WHERE {' AND '.join(clauses)}", params

    def _write(self, document: dict[str, Any]) -> None:
        with self.database.lock:
            self.database.connection.execute(
                f'INSERT INTO "{self.name}" (_id, doc) VALUES (?, ?) '
                "ON CONFLICT(_id) DO UPDATE SET doc = excluded.doc",
                (str(document["_id"]), json.dumps(document, default=str)),
            )
            self.database.connection.commit()

    # --- reads ----------------------------------------------------------

    def find_one(
        self, query: dict[str, Any] | None = None, projection: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        for document in self._rows(query):
            return project(document, projection)
        return None

    def find(
        self, query: dict[str, Any] | None = None, projection: dict[str, Any] | None = None
    ) -> LocalCursor:
        return LocalCursor([project(d, projection) for d in self._rows(query)])

    def count_documents(self, query: dict[str, Any] | None = None) -> int:
        return len(self._rows(query))

    def distinct(self, field: str, query: dict[str, Any] | None = None) -> list[Any]:
        seen: list[Any] = []
        for document in self._rows(query):
            value = document.get(field)
            # Mongo flattens a list field into its members here.
            for item in value if isinstance(value, list) else [value]:
                if item is not None and item not in seen:
                    seen.append(item)
        return seen

    def aggregate(self, pipeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
        raise UnsupportedQueryError(
            "aggregate is not available on the local store; "
            "read the documents and combine them in Python"
        )

    # --- writes ---------------------------------------------------------

    def insert_one(self, document: dict[str, Any]) -> InsertResult:
        self._ensure()
        if "_id" not in document:
            import uuid

            document = {**document, "_id": str(uuid.uuid4())}
        if self.find_one({"_id": document["_id"]}) is not None:
            raise DuplicateKeyError(f"duplicate _id {document['_id']!r}")
        self._write(dict(document))
        return InsertResult(document["_id"])

    def insert_many(self, documents: list[dict[str, Any]]) -> None:
        for document in documents:
            self.insert_one(document)

    def update_one(
        self, query: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> UpdateResult:
        self._ensure()
        found = self._rows(query)
        if found:
            document = found[0]
            apply_update(document, update, inserting=False)
            self._write(document)
            return UpdateResult(matched=1, upserted=None)
        if not upsert:
            return UpdateResult(matched=0, upserted=None)

        document = seed_from(query)
        apply_update(document, update, inserting=True)
        if "_id" not in document:
            import uuid

            document["_id"] = str(uuid.uuid4())
        self._write(document)
        return UpdateResult(matched=0, upserted=document["_id"])

    def update_many(self, query: dict[str, Any], update: dict[str, Any]) -> UpdateResult:
        self._ensure()
        found = self._rows(query)
        for document in found:
            apply_update(document, update, inserting=False)
            self._write(document)
        return UpdateResult(matched=len(found), upserted=None)

    def delete_one(self, query: dict[str, Any]) -> DeleteResult:
        found = self._rows(query)
        if not found:
            return DeleteResult(0)
        self._delete(found[0]["_id"])
        return DeleteResult(1)

    def delete_many(self, query: dict[str, Any]) -> DeleteResult:
        found = self._rows(query)
        for document in found:
            self._delete(document["_id"])
        return DeleteResult(len(found))

    def _delete(self, identifier: Any) -> None:
        with self.database.lock:
            self.database.connection.execute(
                f'DELETE FROM "{self.name}" WHERE _id = ?', (str(identifier),)
            )
            self.database.connection.commit()

    def find_one_and_update(
        self, query: dict[str, Any], update: dict[str, Any], return_document: Any = None
    ) -> dict[str, Any] | None:
        self._ensure()
        found = self._rows(query)
        if not found:
            return None
        before = json.loads(json.dumps(found[0], default=str))
        document = found[0]
        apply_update(document, update, inserting=False)
        self._write(document)
        # pymongo's ReturnDocument.AFTER is truthy, BEFORE is falsy.
        return document if bool(return_document) else before

    def find_one_and_delete(self, query: dict[str, Any]) -> dict[str, Any] | None:
        found = self._rows(query)
        if not found:
            return None
        self._delete(found[0]["_id"])
        return found[0]

    # --- indexes --------------------------------------------------------

    def create_index(self, keys: Any, **options: Any) -> None:
        """Build a SQLite index for the fields a caller declared.

        The stages already declare the indexes they need, so this reuses those
        declarations rather than asking anyone to write them twice. `unique` is
        honoured; a TTL (`expireAfterSeconds`) is not, because SQLite has no
        background expiry — the collections that use one filter on the same
        field when they read, so an unexpired row is excluded rather than
        acted upon.
        """
        self._ensure()
        pairs = [keys] if isinstance(keys, tuple) else keys
        if isinstance(pairs, str):
            pairs = [(pairs, 1)]
        fields = [field for field, _direction in pairs]
        for field in fields:
            if not all(c.isalnum() or c in "_." for c in field):
                raise ValueError(f"unusable index field: {field!r}")

        name = f"ix_{self.name}__" + "__".join(f.replace(".", "_") for f in fields)
        columns = ", ".join(f"json_extract(doc, '$.{field}')" for field in fields)
        unique = "UNIQUE " if options.get("unique") else ""
        with self.database.lock:
            self.database.connection.execute(
                f'CREATE {unique}INDEX IF NOT EXISTS "{name}" ON "{self.name}" ({columns})'
            )
            self.database.connection.commit()


class LocalCursor:
    """What `find` returns, with the chaining the stages use."""

    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents

    def sort(self, key_or_list: Any, direction: int | None = None) -> LocalCursor:
        if isinstance(key_or_list, str):
            fields = [(key_or_list, direction if direction is not None else 1)]
        else:
            fields = list(key_or_list)
        self.documents.sort(key=sort_key(fields))
        return self

    def limit(self, count: int) -> LocalCursor:
        if count:
            self.documents = self.documents[:count]
        return self

    def skip(self, count: int) -> LocalCursor:
        self.documents = self.documents[count:]
        return self

    def __iter__(self):
        return iter(self.documents)

    def __len__(self) -> int:
        return len(self.documents)


class DuplicateKeyError(Exception):
    """Named to match pymongo's, which callers check by class name."""


class InsertResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id


class UpdateResult:
    def __init__(self, matched: int, upserted: Any) -> None:
        self.matched_count = matched
        self.modified_count = matched
        self.upserted_id = upserted


class DeleteResult:
    def __init__(self, deleted: int) -> None:
        self.deleted_count = deleted


class LocalDatabase:
    """Collections in one SQLite file, reached as attributes like pymongo's."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False with one lock around every statement: the API
        # serves requests on a thread pool, and a connection per thread would
        # multiply the writers SQLite allows.
        self.connection = sqlite3.connect(str(self.path), check_same_thread=False)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=NORMAL")
        self.lock = threading.Lock()
        self._collections: dict[str, LocalCollection] = {}

    def collection(self, name: str) -> LocalCollection:
        if name not in self._collections:
            self._collections[name] = LocalCollection(self, name)
        return self._collections[name]

    def __getattr__(self, name: str) -> LocalCollection:
        if name.startswith("_"):
            raise AttributeError(name)
        return self.collection(name)

    def __getitem__(self, name: str) -> LocalCollection:
        return self.collection(name)

    def list_collection_names(self) -> list[str]:
        with self.lock:
            rows = self.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        return sorted(row[0] for row in rows)

    def close(self) -> None:
        self.connection.close()
