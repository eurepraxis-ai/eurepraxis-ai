"""Document bytes, read from wherever this run keeps them.

The implementation moved to `eurepraxis_store.objects`, which serves a bucket
when the run is hosted and a directory when it is local. The names stay here
because `worker` and `graph` import them from this module.
"""

from __future__ import annotations

from eurepraxis_store.objects import ObjectMissingError, exists, get, put

__all__ = ["ObjectMissingError", "exists", "get", "put"]
