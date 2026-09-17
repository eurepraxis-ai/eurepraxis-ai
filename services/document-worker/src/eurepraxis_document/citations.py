"""Parse the reference lists both document formats already carry.

A review's bibliography is a curated reading list: an expert's judgement about
what matters in a field, assembled at a cost no keyword search reproduces.
Parsing it turns one retrieved paper into its neighbourhood.

It also makes corroboration honest. Three papers citing the same source are not
three independent witnesses, however separate their authors — they are
repeating something. That cannot be detected without the graph.

Both parsers take a document and return references. Neither resolves anything:
matching a reference to a paper in the corpus is a separate step, because a
reference is a claim about a paper that may or may not turn out to exist.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree import ElementTree

TEI_NS = "{http://www.tei-c.org/ns/1.0}"
XLINK_NS = "{http://www.w3.org/1999/xlink}"

#: A DOI appearing inside a free-text citation string.
_DOI_IN_TEXT = re.compile(r"\b(10\.\d{4,9}/[^\s,;]+)", re.I)
_TRAILING = ".,;:)]}>\"'"


@dataclass(frozen=True, slots=True)
class Citation:
    """A reference one paper makes to another."""

    label: str | None
    doi: str | None = None
    pmid: str | None = None
    arxiv: str | None = None
    title: str | None = None
    year: int | None = None
    authors: tuple[str, ...] = ()
    raw: str | None = None

    @property
    def identifier(self) -> str | None:
        """The strongest identifier this reference carries, if any.

        A reference without one can still be counted and read, but cannot be
        matched to a paper reliably: titles collide and abbreviations vary.
        """
        if self.doi:
            return f"doi:{self.doi.lower()}"
        if self.pmid:
            return f"PMID:{self.pmid}"
        if self.arxiv:
            return f"arXiv:{self.arxiv}"
        return None

    @property
    def resolvable(self) -> str | None:
        """The form `eurepraxis resolve` accepts, for expanding the corpus."""
        if self.doi:
            return self.doi
        if self.pmid:
            return f"PMID:{self.pmid}"
        if self.arxiv:
            return f"10.48550/arXiv.{self.arxiv}"
        return None


def _clean_doi(raw: str) -> str:
    return raw.strip().rstrip(_TRAILING).removeprefix("https://doi.org/").removeprefix("doi:")


def _name(person: ElementTree.Element) -> str | None:
    """Assemble a name from its parts.

    GROBID emits the parts as adjacent elements with no whitespace between the
    tags, so flattening the text runs them together — "JimmyLei Ba". The parts
    have to be joined explicitly.
    """
    parts = [joined for child in person if (joined := " ".join("".join(child.itertext()).split()))]
    return " ".join(parts) or _text(person)


def _text(element: ElementTree.Element | None) -> str | None:
    if element is None:
        return None
    joined = " ".join("".join(element.itertext()).split())
    return joined or None


def from_jats(xml: str) -> list[Citation]:
    """Parse a JATS reference list.

    Publishers tag identifiers as `ext-link` elements, so the DOI and PMID are
    available directly rather than having to be recovered from the citation
    text.
    """
    root = ElementTree.fromstring(xml)
    citations: list[Citation] = []

    for ref in root.findall(".//ref-list/ref") or root.findall(".//ref"):
        links = {
            link.get("ext-link-type"): (link.get(f"{XLINK_NS}href") or link.get("href"))
            for link in ref.findall(".//ext-link")
        }

        raw = _text(ref.find(".//named-content[@content-type='citation-string']")) or _text(
            ref.find(".//mixed-citation")
        )

        doi = links.get("doi")
        if not doi and raw and (match := _DOI_IN_TEXT.search(raw)):
            doi = match.group(1)

        citations.append(
            Citation(
                label=_text(ref.find("label")),
                doi=_clean_doi(doi) if doi else None,
                pmid=links.get("pmid"),
                title=_text(ref.find(".//article-title")),
                year=_year(_text(ref.find(".//year"))),
                authors=tuple(
                    name for element in ref.findall(".//string-name") if (name := _text(element))
                ),
                raw=raw,
            )
        )

    return citations


def from_tei(xml: str) -> list[Citation]:
    """Parse a GROBID reference list.

    GROBID reconstructs references from the printed page, so identifiers are
    present only when the paper printed them. Titles and authors are usually
    recovered even when no identifier was.
    """
    root = ElementTree.fromstring(xml)
    citations: list[Citation] = []

    for bibl in root.findall(f".//{TEI_NS}listBibl/{TEI_NS}biblStruct"):
        identifiers = {
            (idno.get("type") or "").lower(): _text(idno)
            for idno in bibl.findall(f".//{TEI_NS}idno")
        }

        arxiv = identifiers.get("arxiv")
        if arxiv:
            arxiv = arxiv.removeprefix("arXiv:").removeprefix("arxiv:")

        # The article title, falling back to the volume it appeared in.
        title = _text(bibl.find(f".//{TEI_NS}analytic/{TEI_NS}title")) or _text(
            bibl.find(f".//{TEI_NS}monogr/{TEI_NS}title")
        )

        date = bibl.find(f".//{TEI_NS}imprint/{TEI_NS}date")
        year = _year(date.get("when") if date is not None else None)

        citations.append(
            Citation(
                label=bibl.get("{http://www.w3.org/XML/1998/namespace}id"),
                doi=_clean_doi(identifiers["doi"]) if identifiers.get("doi") else None,
                pmid=identifiers.get("pmid"),
                arxiv=arxiv,
                title=title,
                year=year,
                authors=tuple(
                    name
                    for person in bibl.findall(f".//{TEI_NS}persName")
                    if (name := _name(person))
                ),
                raw=_text(bibl.find(f".//{TEI_NS}note")),
            )
        )

    return citations


def _year(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"\b(1[89]\d{2}|20\d{2})\b", value)
    return int(match.group(1)) if match else None


def parse(data: bytes | str, parser: str) -> list[Citation]:
    """Parse whichever format the document was stored in."""
    xml = data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data

    try:
        return from_tei(xml) if parser == "grobid" else from_jats(xml)
    except ElementTree.ParseError:
        return []
