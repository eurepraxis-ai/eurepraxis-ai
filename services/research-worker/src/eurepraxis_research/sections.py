"""Which sections carry science, and which carry paperwork.

Papers end with boilerplate: funding, competing interests, data availability,
ethics approval. Extracting claims from it is not merely wasteful — it is
actively misleading downstream, because boilerplate corroborates *perfectly*
across papers while real findings rarely do. Every paper declares no competing
interests, so "the authors reported no conflicts of interest" arrives looking
like the best-supported finding in the corpus.

Matching is exact rather than substring. "Ethics statement" is paperwork;
"Challenges, Ethics and Equity" is an argument.
"""

from __future__ import annotations

import re

_PUNCTUATION = re.compile(r"[^a-z0-9 ]+")

#: Section titles whose content is administrative rather than scientific.
ADMINISTRATIVE = frozenset(
    {
        "abbreviations",
        "acknowledgement",
        "acknowledgements",
        "acknowledgment",
        "acknowledgments",
        "additional information",
        "author contributions",
        "author information",
        "authors contributions",
        "availability of data and materials",
        "competing interest",
        "competing interests",
        "conflict of interest",
        "conflicts of interest",
        "consent for publication",
        "contributor information",
        "data availability",
        "data availability statement",
        "declaration of competing interest",
        "declaration of interests",
        "ethical statement",
        "ethics approval",
        "ethics approval and consent to participate",
        "ethics statement",
        "financial support",
        "funding",
        "funding statement",
        "publisher's note",
        "supplementary information",
        "supplementary material",
        "supplementary materials",
    }
)


def normalise(section: str | None) -> str:
    if not section:
        return ""
    # Strip any leading numbering GROBID attaches, then punctuation.
    without_number = re.sub(r"^[\d.]+\s*", "", section.strip())
    return _PUNCTUATION.sub("", without_number.lower()).strip()


def is_administrative(section: str | None) -> bool:
    """Whether a section holds paperwork rather than science."""
    return normalise(section) in ADMINISTRATIVE


def scientific(passages: list[dict]) -> list[dict]:
    """Drop passages whose section is administrative."""
    return [p for p in passages if not is_administrative(p.get("section"))]
