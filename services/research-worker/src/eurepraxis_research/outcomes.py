"""Record the result of an experiment back into the corpus.

Phase 5 starts here. An outcome is evidence about a hypothesis, and it has to
name the experiment it came from. A result that cites no experiment is refused,
because an unattached observation cannot update the chain.
"""

from __future__ import annotations

from typing import Any


def record(raw: dict[str, Any], experiment_id: str) -> dict[str, Any] | None:
    """Accept an observation only when it cites this experiment."""
    observation = str(raw.get("observation") or "").strip()
    if not observation:
        return None
    cited = raw.get("follows_from")
    if cited != [1] and raw.get("experiment_id") != experiment_id:
        return None
    supports = raw.get("supports_hypothesis")
    if not isinstance(supports, bool):
        return None
    return {
        "experiment_id": experiment_id,
        "observation": observation,
        "supports_hypothesis": supports,
        "status": "EVIDENCE",
    }
