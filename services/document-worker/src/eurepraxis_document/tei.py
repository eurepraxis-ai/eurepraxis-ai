"""Parse GROBID TEI into passages carrying section and page provenance.

This module is the reason the pipeline runs PDFs through GROBID rather than
handing them to an LLM. A passage that knows the section and page it came from
can anchor a claim; a chunk of undifferentiated text cannot.

GROBID must be called with ``teiCoordinates`` for page numbers to be present at
all, and with ``segmentSentences`` for passages to be sentence-sized.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID
from xml.etree import ElementTree

from eurepraxis_schemas import Passage

TEI_NS = "http://www.tei-c.org/ns/1.0"
_NS = {"tei": TEI_NS}

#: GROBID coordinates are `page,x,y,width,height` groups joined by `;`.
_COORD = re.compile(r"^(\d+),")


@dataclass(frozen=True, slots=True)
class Section:
    """A section heading, e.g. `n="3.2"`, `Attention`."""

    number: str | None
    title: str

    def label(self) -> str:
        return f"{self.number} {self.title}".strip() if self.number else self.title


def parse(tei: str, document_id: UUID) -> list[Passage]:
    """Parse a TEI document into ordered passages.

    Passages are numbered across the whole document, so `ordinal` is a stable
    address into it.
    """
    root = ElementTree.fromstring(tei)
    passages: list[Passage] = []

    abstract = root.find(".//tei:profileDesc/tei:abstract", _NS)
    if abstract is not None:
        _collect(abstract, Section(None, "Abstract"), document_id, passages)

    body = root.find(".//tei:text/tei:body", _NS)
    if body is not None:
        for div in body.findall("tei:div", _NS):
            _collect(div, _section_of(div), document_id, passages)

    return passages


def _section_of(div: ElementTree.Element) -> Section:
    head = div.find("tei:head", _NS)
    if head is None:
        return Section(None, "")
    return Section(head.get("n"), _text_of(head))


def _collect(
    container: ElementTree.Element,
    section: Section,
    document_id: UUID,
    passages: list[Passage],
) -> None:
    """Append every passage in `container`, preferring sentences over paragraphs."""
    for paragraph in container.iter(f"{{{TEI_NS}}}p"):
        sentences = paragraph.findall("tei:s", _NS)

        # Without segmentSentences GROBID emits no <s>, so the paragraph is the
        # finest addressable unit available.
        elements = sentences if sentences else [paragraph]

        for element in elements:
            text = _text_of(element)
            if not text:
                continue
            passages.append(
                Passage(
                    document_id=document_id,
                    ordinal=len(passages),
                    text=text,
                    section=section.label() or None,
                    page=_page_of(element),
                )
            )


def _text_of(element: ElementTree.Element) -> str:
    """Flatten an element's text, including inline markup.

    Citations arrive as inline `<ref>` elements inside a sentence, so taking
    only `element.text` would silently truncate at the first citation.
    """
    return " ".join("".join(element.itertext()).split())


def _page_of(element: ElementTree.Element) -> int | None:
    """The page a passage *begins* on.

    Sentences routinely straddle a page break, in which case the coordinate
    string carries several pages. The first is where the statement starts, which
    is the page a reader would be sent to, so that is what is recorded.
    """
    coords = element.get("coords")
    if not coords:
        return None

    match = _COORD.match(coords)
    return int(match.group(1)) if match else None
