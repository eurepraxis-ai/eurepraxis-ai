"""PyMuPDF passages record the page and leave the section empty."""

from uuid import UUID

import fitz
from eurepraxis_document.pdf import passages_from_pdf


def test_a_text_page_becomes_a_passage_on_that_page():
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Hydroxyurea raises fetal hemoglobin in children enrolled for twelve months.",
    )
    data = document.tobytes()

    passages = passages_from_pdf(data, UUID("00000000-0000-0000-0000-000000000002"))

    assert len(passages) == 1
    assert passages[0].page == 1
    assert passages[0].section is None
    assert "fetal hemoglobin" in passages[0].text
