"""Page-level passages from a PDF when GROBID is not reachable.

GROBID remains the parser that knows sections. This one only knows pages, and
the passage records that, so a reader can tell a missing section from a
missing parser.
"""

from __future__ import annotations

from uuid import UUID

import fitz
from eurepraxis_schemas import Passage


def passages_from_pdf(data: bytes, document_id: UUID) -> list[Passage]:
    """One passage per non-empty block, with the page it was read from."""
    document = fitz.open(stream=data, filetype="pdf")
    passages: list[Passage] = []
    ordinal = 0
    for index, page in enumerate(document, start=1):
        for block in page.get_text("text").split("\n\n"):
            text = " ".join(block.split())
            if len(text) < 40:
                continue
            passages.append(
                Passage(
                    document_id=document_id,
                    ordinal=ordinal,
                    text=text,
                    section=None,
                    page=index,
                )
            )
            ordinal += 1
    return passages
