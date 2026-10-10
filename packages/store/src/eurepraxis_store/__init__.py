"""Where every stage gets its database.

Twenty-one modules each carried their own copy of this factory, so there was no
single place to decide what a database is. There is now, and the decision it
makes is which tier is running:

A hosted run talks to MongoDB, because several workers write the same
collections at once and a server is what arbitrates that.

A Bench run talks to one SQLite file, because it is one person on one machine
and requiring them to operate a database server to read their own papers is
not a reasonable price for free software.

Set EUREPRAXIS_LOCAL=1, or point EUREPRAXIS_DATA at a directory, and the local
store is used. Otherwise MONGODB_URI is, exactly as before.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from eurepraxis_store.local import LocalDatabase
from eurepraxis_store.query import UnsupportedQueryError

load_dotenv()

__all__ = ["LocalDatabase", "UnsupportedQueryError", "data_dir", "database", "local"]

DEFAULT_DIR = "~/.eurepraxis"


def local() -> bool:
    """Whether this process keeps its data in a file rather than on a server."""
    flag = (os.getenv("EUREPRAXIS_LOCAL") or "").strip().lower()
    if flag in {"1", "true", "yes", "on"}:
        return True
    if flag in {"0", "false", "no", "off"}:
        return False
    # An explicit data directory is a choice of the local tier by itself: it
    # means nothing to a deployment talking to MongoDB.
    return bool(os.getenv("EUREPRAXIS_DATA"))


def data_dir() -> Path:
    """Where a local run keeps everything: the database and the documents."""
    return Path(os.getenv("EUREPRAXIS_DATA") or DEFAULT_DIR).expanduser()


def database() -> Any:
    """The database this process should use."""
    if local():
        return LocalDatabase(data_dir() / "eurepraxis.sqlite3")

    from pymongo import MongoClient

    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    name = os.getenv("MONGODB_DATABASE", "eurepraxis")
    # The timeout is short on purpose: a stage that cannot reach the server
    # should say so rather than hang for the driver's default half-minute.
    return MongoClient(uri, serverSelectionTimeoutMS=1500)[name]
