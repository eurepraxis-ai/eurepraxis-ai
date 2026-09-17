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


# A real post from the Bioinformatics channel, reduced to its structure. The
# synthetic fixture above missed two things this one has: a different leading
# emoji, and a title containing a colon.
TITLE = (
    "Deep Learning-Assisted Prioritization of Candidate Drug Targets in "
    "Tumors Using Spatial Multi-Omics: A Review"
)

REAL_POST = f"""\U0001f4c3 {TITLE}

\U0001f4d5 Journal: Biology (I.F.=4.3)

\U0001f5d3 Publish year: 2026

\U0001f9d1‍\U0001f4bb Authors: Yuxian Liu, Xueyan Zhou, Junyuan Zhang

\U0001f3e2 Universities: Anhui University of Science & Technology, Huainan, China

\U0001f4ce Study the paper

\U0001f4f2 Channel: @Bioinformatics
#review #ai #spatialmultiomics #drugdiscovery"""


def test_the_real_posts_study_link_resolves_to_its_doi():
    found = extract(REAL_POST, urls=["https://doi.org/10.3390/biology15181601"])

    assert found == [Reference("doi", "10.3390/biology15181601")]


def test_the_title_is_recovered_without_its_decoration():
    # Channels prefix titles with an emoji that differs between channels and
    # between posts, so it cannot be matched against a fixed list.
    assert title_of(REAL_POST) == TITLE


def test_markdown_emphasis_is_stripped_from_a_title():
    # Telethon's `.text` re-renders markdown from the message entities, so a
    # bold title arrives wrapped in asterisks.
    assert title_of("\U0001f4c3 **A bold title long enough to be a real one**") == (
        "A bold title long enough to be a real one"
    )


def test_a_title_containing_a_colon_is_not_mistaken_for_a_label():
    # Scientific titles contain colons constantly.
    assert title_of("\U0001f9ec SARS-CoV-2: origins of a pandemic virus and its spread") == (
        "SARS-CoV-2: origins of a pandemic virus and its spread"
    )


def test_every_labelled_metadata_line_is_skipped():
    for line in [
        "\U0001f4d5 Journal: Biology (I.F.=4.3)",
        "\U0001f5d3 Publish year: 2026",
        "\U0001f9d1 Authors: Yuxian Liu, Xueyan Zhou, Junyuan Zhang",
        "\U0001f3e2 Universities: Anhui University of Science & Technology",
        "\U0001f4f2 Channel: @Bioinformatics",
    ]:
        assert title_of(line) is None, line


def test_hashtag_and_handle_rows_are_not_titles():
    assert title_of("#review #ai #spatialmultiomics #drugdiscovery") is None
    assert title_of("@Bioinformatics") is None


# Every one of these arrived from a real channel post and resolved to nothing,
# because the publisher's path was taken as part of the identifier.
def test_a_view_segment_is_not_part_of_the_doi():
    assert clean_doi("10.3389/fbinf.2026.1822526/full") == "10.3389/fbinf.2026.1822526"
    assert clean_doi("10.3389/fmolb.2026.1719817/full") == "10.3389/fmolb.2026.1719817"


def test_a_file_extension_is_not_part_of_the_doi():
    assert clean_doi("10.1007/s11831-026-10743-z.pdf") == "10.1007/s11831-026-10743-z"


def test_a_publishers_file_suffix_is_not_part_of_the_doi():
    assert clean_doi("10.1186/s13040-026-00577-7_reference.pdf") == "10.1186/s13040-026-00577-7"


def test_an_internal_article_id_and_repeated_filename_are_dropped():
    assert (
        clean_doi("10.1093/bioinformatics/btag353/68463516/btag353.pdf")
        == "10.1093/bioinformatics/btag353"
    )


def test_a_doi_with_legitimate_slashes_survives_cleaning():
    # Over-trimming would turn resolvable references into missing papers, so
    # identifiers that merely contain slashes must be left alone.
    assert clean_doi("10.1093/bioinformatics/btag353") == "10.1093/bioinformatics/btag353"
    assert clean_doi("10.1038/s41586-020-2649-2") == "10.1038/s41586-020-2649-2"
    assert clean_doi("10.1002/(SICI)1097-0258") == "10.1002/(SICI)1097-0258"


def test_cleaning_applies_when_the_doi_comes_from_a_url():
    found = from_url("https://www.frontiersin.org/articles/10.3389/fbinf.2026.1822526/full")

    assert found == Reference("doi", "10.3389/fbinf.2026.1822526")
