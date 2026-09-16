"""GROBID TEI parsing is where page- and section-level provenance is either
established or silently lost, so it is tested against recorded GROBID output."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from eurepraxis_document.tei import parse

FIXTURE = (Path(__file__).parent / "fixtures" / "grobid.tei.xml").read_text()


def passages():
    return parse(FIXTURE, uuid4())


def test_every_passage_is_addressable():
    parsed = passages()

    assert len(parsed) == 5
    assert [p.ordinal for p in parsed] == [0, 1, 2, 3, 4]
    assert len({p.id for p in parsed}) == 5


def test_passages_carry_the_section_they_came_from():
    parsed = passages()

    assert parsed[0].section == "Abstract"
    assert parsed[1].section == "1 Introduction"
    assert parsed[3].section == "3.2 Attention"
    # A head with no number is still a usable section label.
    assert parsed[4].section == "Acknowledgements"


def test_passages_carry_the_page_they_begin_on():
    parsed = passages()

    assert parsed[0].page == 1
    assert parsed[1].page == 2
    assert parsed[2].page == 2


def test_a_sentence_spanning_a_page_break_records_where_it_starts():
    # coords="3,...;4,..." - the reader should be sent to page 3, where the
    # statement begins, not page 4 where it happens to end.
    spanning = passages()[3]

    assert spanning.page == 3


def test_inline_citations_do_not_truncate_a_passage():
    # <ref> elements sit inside the sentence; taking only element.text would
    # silently cut the passage at the first citation.
    introduction = passages()[1]

    assert "[13]" in introduction.text
    assert introduction.text.endswith("state of the art approaches.")


def test_paragraphs_without_sentence_segmentation_still_parse():
    # GROBID emits no <s> unless segmentSentences is requested; the paragraph is
    # then the finest addressable unit, and must not be dropped.
    acknowledgements = passages()[4]

    assert acknowledgements.text.startswith("We are grateful")
    assert acknowledgements.page is None


def test_whitespace_is_normalised():
    assert all("\n" not in p.text for p in passages())
    assert all("  " not in p.text for p in passages())
