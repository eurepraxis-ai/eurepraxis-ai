"""Render a sample for a person to judge, and read their judgements back.

The review file deliberately omits the model's own confidence. Showing it
anchors the reviewer, and a measurement of a system's output taken while the
reviewer is being told what the system thought of it is not independent.

The format is Markdown so it can be read and edited anywhere, with one
machine-readable line per item so it can be parsed without being fragile.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .rubric import RUBRICS
from .sample import Item

#: The one line parsed back out of the file.
_VERDICT = re.compile(r"^\s*verdict:\s*(.+?)\s*$", re.I | re.M)
_HEADING = re.compile(r"^###\s+\[(\d+)\]\s+(\w+)\s+`([^`]+)`", re.M)
_NOTES = re.compile(r"^\s*notes:\s*(.*?)\s*$", re.I | re.M)


@dataclass(frozen=True, slots=True)
class Judgement:
    kind: str
    item_id: str
    verdict: str
    notes: str | None
    produced_by: str | None = None


def render(sample: str, items: list[Item]) -> str:
    """Write the review file."""
    if not items:
        return ""

    rubric = RUBRICS[items[0].kind]
    lines: list[str] = []
    add = lines.append

    add(f"# Review: {sample}")
    add("")
    add(f"**{rubric.question}**")
    add("")
    add("Replace each `verdict:` with one of:")
    add("")
    for verdict in rubric.verdicts:
        add(f"- `{verdict.name}` — {verdict.meaning}")
    add("")
    add(
        "Judge only what is shown. `unclear` is a real answer: a verdict you "
        "had to guess at is worse than no verdict, because it will be counted."
    )
    add("")
    add("---")
    add("")

    for position, item in enumerate(items, start=1):
        add(f"### [{position}] {item.kind} `{item.id}`")
        add("")
        add(f"**{item.statement}**")
        add("")
        for line in item.evidence:
            add(line)
        add("")
        for key, value in item.context.items():
            if value:
                add(f"*{key}:* {value}")
        add("")
        add("```")
        add("verdict:")
        add("notes:")
        add("```")
        add("")

    return "\n".join(lines)


def parse(text: str, items: list[Item]) -> tuple[list[Judgement], list[str]]:
    """Read judgements back, returning them and the ids still unjudged.

    An item left blank is reported rather than dropped: a reviewer who stopped
    halfway should see a rate computed over what they judged, not a silently
    smaller sample.
    """
    by_id = {item.id: item for item in items}
    headings = list(_HEADING.finditer(text))

    judgements: list[Judgement] = []
    judged: set[str] = set()

    for index, heading in enumerate(headings):
        kind, item_id = heading.group(2), heading.group(3)
        start = heading.end()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        block = text[start:end]

        match = _VERDICT.search(block)
        verdict = match.group(1).strip().lower() if match else ""
        if not verdict:
            continue

        rubric = RUBRICS.get(kind)
        if rubric and verdict not in rubric.names:
            # An unrecognised verdict is kept and reported rather than mapped
            # to something plausible, which would fabricate a measurement.
            verdict = f"invalid:{verdict}"

        notes_match = _NOTES.search(block)
        notes = (notes_match.group(1).strip() or None) if notes_match else None

        judgements.append(
            Judgement(
                kind=kind,
                item_id=item_id,
                verdict=verdict,
                notes=notes,
                produced_by=by_id[item_id].produced_by if item_id in by_id else None,
            )
        )
        judged.add(item_id)

    return judgements, [item.id for item in items if item.id not in judged]
