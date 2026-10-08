"""Find biological mentions in a passage without a downloaded model.

SciSpaCy, when the `nlp` extra is installed and a model is present, is the
stronger reader. This function is what runs otherwise: it keeps tokens that
look like the gene and protein names papers actually print, and it does not
guess at ones that are ordinary words.
"""

from __future__ import annotations

import re

# A token of letters and digits, at least length 2. Ordinary words are
# dropped by `_keep`.
_TOKEN = re.compile(r"\b([A-Z][A-Za-z0-9-]{1,15})\b")
_SUFFIXES = ("ase", "in", "gene", "kinase")


def _keep(token: str) -> bool:
    """Gene symbols, hyphenated protein names, and the usual biological suffixes."""
    lower = token.lower()
    if any(character.isdigit() for character in token) or lower.endswith(_SUFFIXES):
        return True
    if "-" in token:
        return True
    letters = token.replace("-", "")
    return letters.isalpha() and letters.isupper() and 2 <= len(letters) <= 6


def mentions(text: str) -> list[str]:
    """Unique mentions, in the order they appear."""
    found: list[str] = []
    seen: set[str] = set()
    for match in _TOKEN.finditer(text):
        token = match.group(1)
        lower = token.lower()
        if not _keep(token) or lower in seen:
            continue
        seen.add(lower)
        found.append(token)
    return found
