"""Parse JATS XML into passages carrying section provenance.

Europe PMC serves open-access full text as JATS, which is publisher-produced
rather than reconstructed from a PDF. Its section structure is therefore more
reliable than GROBID's, but it describes a document, not a printed page, so it
carries **no page numbers**. Passages parsed here record `page=None` rather than
borrowing the article's first page from the front matter: that number is only
correct for content that happens to fall on it, and a provenance system that
guesses is worse than one that admits what it does not know.

Granularity also differs. GROBID can segment sentences; JATS paragraphs are the
finest addressable unit the publisher marked up, so passages here are paragraphs.
Quote verification pins the exact text either way.
"""

from __future__ import annotations

import re
from uuid import UUID
from xml.etree import ElementTree

from eurepraxis_schemas import Passage

#: Elements whose text is a pointer rather than prose. Citation markers sit
#: inline, so keeping them fuses reference digits onto the preceding word --
#: "linear algebra3,4" -- corrupting both the sentence and any claim drawn from
#: it. Their tails are kept, since that is the sentence continuing.
POINTERS = {"xref", "label"}

#: Separators that held citation markers apart and are stranded once those are
#: removed: "algebra<xref>3</xref>,<xref>4</xref>." flattens to "algebra,.".
_STRANDED = re.compile(r"(?:\s*[,;])+(?=\s*[.,;)\]])")
#: Brackets left holding nothing, from "(see <xref>12</xref>)".
_EMPTY_BRACKETS = re.compile(r"\(\s*\)|\[\s*\]")
#: Whitespace pushed in front of punctuation by the removals above.
_SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([.,;:)\]])")


def parse(xml: str, document_id: UUID) -> list[Passage]:
    """Parse a JATS article into ordered passages."""
    root = ElementTree.fromstring(xml)
    passages: list[Passage] = []

    abstract = root.find("./front/article-meta/abstract")
    if abstract is not None:
        _collect(abstract, "Abstract", document_id, passages)

    body = root.find("./body")
    if body is not None:
        _walk(body, None, document_id, passages)

    return passages


def _walk(
    element: ElementTree.Element,
    section: str | None,
    document_id: UUID,
    passages: list[Passage],
) -> None:
    """Descend through sections, carrying the innermost title as the label."""
    for child in element:
        if child.tag == "sec":
            title = child.find("title")
            label = _text_of(title) if title is not None else ""
            # A section without its own title belongs to its parent's.
            _walk(child, label or section, document_id, passages)
        elif child.tag == "p":
            _append(child, section, document_id, passages)


def _collect(
    container: ElementTree.Element,
    section: str,
    document_id: UUID,
    passages: list[Passage],
) -> None:
    for paragraph in container.iter("p"):
        _append(paragraph, section, document_id, passages)


def _append(
    paragraph: ElementTree.Element,
    section: str | None,
    document_id: UUID,
    passages: list[Passage],
) -> None:
    text = _text_of(paragraph)
    if not text:
        return

    passages.append(
        Passage(
            document_id=document_id,
            ordinal=len(passages),
            text=text,
            section=section or None,
            # JATS describes a document, not a printed page.
            page=None,
        )
    )


def _text_of(element: ElementTree.Element) -> str:
    """Flatten an element's prose, dropping pointer markup but keeping its tail."""
    parts: list[str] = []

    if element.text:
        parts.append(element.text)

    def descend(parent: ElementTree.Element) -> None:
        for child in parent:
            if child.tag not in POINTERS:
                if child.text:
                    parts.append(child.text)
                descend(child)
            # The tail belongs to the parent's prose whether or not the child
            # itself was a pointer.
            if child.tail:
                parts.append(child.tail)

    descend(element)
    return _tidy(" ".join("".join(parts).split()))


def _tidy(text: str) -> str:
    """Repair punctuation left dangling by removing inline citation markers."""
    text = _STRANDED.sub("", text)
    text = _EMPTY_BRACKETS.sub("", text)
    text = _SPACE_BEFORE_PUNCTUATION.sub(r"\1", text)
    return " ".join(text.split())
