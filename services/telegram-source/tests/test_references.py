"""Channel posts are written for humans and vary by channel, so extraction
leans on identifiers that cannot be mistaken rather than on the prose."""

from __future__ import annotations

from eurepraxis_telegram.references import (
    Reference,
    clean_doi,
    extract,
    from_url,
    title_of,
    unwrap,
)

# Shaped like a papers channel post: a title line, labelled metadata, and a
# "Study the paper" hyperlink whose URL lives in the message entities.
POST = """\U0001f4c4 Deep learning agents for tumour board decision support

\U0001f4d5 Journal: Journal of Clinical Oncology
\U0001f4dd Publish year: 2026

\U0001f468 Authors: A Nkosi, B Mwansa, C Okafor
\U0001f3db Universities: University of Zambia - Copperbelt University

\U0001f4ce Study the paper

\U0001f4f2 Channel: @Bioinformatics
#review #oncology #ai"""


def test_the_study_link_is_what_the_post_is_about():
    # The hyperlink is the author's own statement of the subject; a DOI in the
    # body may belong to something merely cited.
    found = extract(POST, urls=["https://doi.org/10.1200/JCO.26.00123"])

    assert found[0] == Reference("doi", "10.1200/JCO.26.00123")
    assert found[0].query == "10.1200/JCO.26.00123"


def test_identifiers_are_recognised_in_any_of_the_usual_link_forms():
    assert from_url("https://pubmed.ncbi.nlm.nih.gov/32939066/") == Reference("pmid", "32939066")
    assert from_url("https://arxiv.org/abs/1706.03762v5") == Reference("arxiv", "1706.03762")
    assert from_url("https://arxiv.org/pdf/1706.03762") == Reference("arxiv", "1706.03762")
    assert from_url("https://pmc.ncbi.nlm.nih.gov/articles/PMC7759461/") == Reference(
        "pmc", "PMC7759461"
    )


def test_an_arxiv_reference_resolves_through_its_datacite_doi():
    assert from_url("https://arxiv.org/abs/1706.03762").query == "10.48550/arXiv.1706.03762"


def test_a_tracker_wrapping_the_real_link_is_unwrapped():
    # Resolving the wrapper would fetch the tracker rather than the paper.
    wrapped = "https://example.com/click?u=https%3A%2F%2Fdoi.org%2F10.1038%2Fs41586-020-2649-2"

    assert unwrap(wrapped).endswith("10.1038/s41586-020-2649-2")
    assert from_url(wrapped) == Reference("doi", "10.1038/s41586-020-2649-2")


def test_punctuation_is_not_taken_as_part_of_a_doi():
    assert clean_doi("10.1038/s41586-020-2649-2.") == "10.1038/s41586-020-2649-2"
    assert clean_doi("10.1038/s41586-020-2649-2)") == "10.1038/s41586-020-2649-2"
    assert extract("See 10.1200/JCO.26.00123, published today.")[0].value == "10.1200/JCO.26.00123"


def test_a_post_naming_no_paper_yields_nothing():
    assert extract("Weekly digest coming on Friday. #announcement") == []


def test_repeated_references_are_reported_once():
    found = extract(
        "10.1038/s41586-020-2649-2 and again 10.1038/S41586-020-2649-2",
        urls=["https://doi.org/10.1038/s41586-020-2649-2"],
    )

    assert len(found) == 1


def test_the_title_line_is_recovered_as_a_fallback():
    # Used only when no identifier was found, because a title search can
    # return the wrong paper.
    assert title_of(POST) == "Deep learning agents for tumour board decision support"


def test_labelled_metadata_lines_are_not_mistaken_for_a_title():
    assert title_of("\U0001f4d5 Journal: Nature\n\U0001f4dd Publish year: 2026") is None


def test_a_post_with_several_papers_keeps_them_all():
    found = extract(
        "Two papers today.",
        urls=[
            "https://doi.org/10.1038/s41586-020-2649-2",
            "https://pubmed.ncbi.nlm.nih.gov/32015507/",
        ],
    )

    assert [f.kind for f in found] == ["doi", "pmid"]
