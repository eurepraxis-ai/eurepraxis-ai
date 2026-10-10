"""Draw a review file, score one, or bin stored confidence.

uv run python -m eurepraxis_evaluation draw --kind problem --size 20 --seed 1 --out review.md
uv run python -m eurepraxis_evaluation score review.md
uv run python -m eurepraxis_evaluation calibrate
"""

from __future__ import annotations

import argparse
import sys

from .calibrate import reliability
from .report import render as render_report
from .review import parse, render
from .rubric import RUBRICS
from .sample import DRAW, sample_id


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def _draw(kind: str, size: int, seed: int, out: str) -> int:
    items = DRAW[kind](database(), size, seed)
    name = sample_id(kind, size, seed)
    text = render(name, items)
    with open(out, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(f"{name}  {len(items)} items  {out}")
    return 0


def _score(path: str) -> int:
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    judgements, unjudged = parse(text, [])
    sample = path
    print(render_report(sample, judgements, unjudged))
    return 0


def _pairs(db) -> list[tuple[float, bool]]:
    pairs: list[tuple[float, bool]] = []
    for doc in db.judgements.find({}):
        rubric = RUBRICS.get(doc.get("kind"))
        confidence = doc.get("confidence")
        if rubric is None or not isinstance(confidence, int | float):
            continue
        good = rubric.is_good(str(doc.get("verdict")))
        if good is None:
            continue
        pairs.append((float(confidence), good))
    return pairs


def _calibrate() -> int:
    try:
        pairs = _pairs(database())
    except Exception as exc:  # noqa: BLE001 - no store means no calibration
        print(f"confidence stays uncalibrated ({exc})")
        return 0

    result = reliability(pairs)
    if not result["calibrated"]:
        print("confidence stays uncalibrated (no judgements)")
        return 0

    print("confidence bins from stored judgements; these do not rank records")
    for row in result["bins"]:
        print(f"  {row['low']:.2f}-{row['high']:.2f}  n={row['count']}  rate={row['rate']:.2f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure pipeline output")
    sub = parser.add_subparsers(dest="command", required=True)

    draw = sub.add_parser("draw", help="Write a review file for one kind")
    draw.add_argument("--kind", required=True, choices=sorted(DRAW))
    draw.add_argument("--size", type=int, default=20)
    draw.add_argument("--seed", type=int, default=1)
    draw.add_argument("--out", required=True)

    score = sub.add_parser("score", help="Turn a filled review file into a rate")
    score.add_argument("path")

    sub.add_parser("calibrate", help="Bin stored confidence against judgements")

    args = parser.parse_args(argv)
    if args.command == "draw":
        return _draw(args.kind, args.size, args.seed, args.out)
    if args.command == "score":
        return _score(args.path)
    return _calibrate()


if __name__ == "__main__":
    sys.exit(main())
