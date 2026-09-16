"""JATS is publisher-produced structure rather than a reconstruction from a PDF,
so it is more reliable about sections and silent about pages. Both matter to
provenance, and both are tested here."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from eurepraxis_document.jats import _tidy, parse

FIXTURE = (Path(__file__).parent / "fixtures" / "europepmc.jats.xml").read_text()


def passages():
    return parse(FIXTURE, uuid4())


def test_the_abstract_and_body_are_both_addressable():
    parsed = passages()

    assert parsed[0].section == "Abstract"
    assert [p.ordinal for p in parsed] == list(range(len(parsed)))


def test_inline_citation_markers_do_not_fuse_onto_words():
    # Naive flattening yields "linear algebra3,4", which is not a word and
    # corrupts any claim drawn from the sentence.
    body = passages()[1]

    assert "algebra3" not in body.text
    assert body.text.endswith("implementations of linear algebra.")


def test_punctuation_stranded_by_removing_citations_is_repaired():
    parsed = passages()

    assert "( )" not in parsed[2].text
    assert parsed[2].text == "Earlier work is described elsewhere."


def test_nested_sections_use_their_own_title():
    sections = {p.section for p in passages()}

    assert "Broadcasting" in sections


def test_an_untitled_subsection_inherits_its_parent_section():
    # Otherwise the passage would lose its location entirely.
    untitled = next(p for p in passages() if "no title of its own" in p.text)

    assert untitled.section == "NumPy arrays"


def test_real_inline_markup_is_kept_as_prose():
    emphasised = next(p for p in passages() if "central data structure" in p.text)

    assert "vectorised operations" in emphasised.text


def test_jats_passages_carry_no_page_rather_than_a_guessed_one():
    # The front matter offers fpage=357, but that is the article's first page,
    # correct only for whatever happens to fall on it. Guessing would be worse
    # than admitting the page is unknown.
    assert all(p.page is None for p in passages())


def test_figure_captions_are_not_treated_as_body_prose():
    texts = [p.text for p in passages()]

    assert not any("not body prose" in t for t in texts)
    assert any("Real prose after a figure" in t for t in texts)


def test_tidy_leaves_ordinary_prose_alone():
    assert _tidy("Results, however, were mixed.") == "Results, however, were mixed."
