"""Reliability of stored confidence, from judgements a person recorded.

An empty judgement set leaves confidence uncalibrated. These bins are a
measurement. They are not used to rank records.
"""

from __future__ import annotations


def reliability(pairs: list[tuple[float, bool]], bins: int = 10) -> dict:
    """Bin `(confidence, was_good)` pairs. Empty input stays uncalibrated."""
    if not pairs or bins < 1:
        return {"calibrated": False, "bins": []}

    width = 1.0 / bins
    rows = []
    for index in range(bins):
        low = index * width
        high = 1.0 if index == bins - 1 else (index + 1) * width
        group = [
            good
            for confidence, good in pairs
            if low <= confidence <= high
            if index == bins - 1 or confidence < high
        ]
        if not group:
            continue
        rows.append(
            {
                "low": round(low, 2),
                "high": round(high, 2),
                "count": len(group),
                "rate": sum(group) / len(group),
            }
        )
    return {"calibrated": bool(rows), "bins": rows}
