"""Passages from an HTML article, using the standard library.

This is the reader for pages that are already text. It drops script and style
and keeps paragraph breaks. It does not run a browser.
"""

from __future__ import annotations

from html.parser import HTMLParser
from uuid import UUID

from eurepraxis_schemas import Passage

_SKIP = {"script", "style", "noscript"}
_BREAK = {"p", "h1", "h2", "h3", "h4", "li", "br", "div", "section", "article"}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in _SKIP:
            self._skip += 1
        if tag in _BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP and self._skip:
            self._skip -= 1
        if tag in _BREAK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        self.parts.append(data)


def article_text(markup: str) -> str:
    """Visible text, one paragraph per block the page marked as one."""
    parser = _Text()
    parser.feed(markup)
    lines = [line.strip() for line in "".join(parser.parts).splitlines()]
    return "\n".join(line for line in lines if line)


def passages_from_html(markup: str, document_id: UUID) -> list[Passage]:
    """One passage per paragraph of at least 40 characters. No page number."""
    passages: list[Passage] = []
    for ordinal, paragraph in enumerate(article_text(markup).split("\n")):
        text = " ".join(paragraph.split())
        if len(text) < 40:
            continue
        passages.append(
            Passage(
                document_id=document_id,
                ordinal=ordinal,
                text=text,
                section=None,
                page=None,
            )
        )
    return passages
