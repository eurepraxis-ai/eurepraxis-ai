"""Reference lists are how one paper becomes its neighbourhood, and how
corroboration stops being naive: papers citing the same source are repeating
it, not independently confirming it."""

from __future__ import annotations

from eurepraxis_document.citations import from_jats, from_tei, parse

JATS = """<?xml version="1.0"?>
<article xmlns:xlink="http://www.w3.org/1999/xlink">
  <back>
    <ref-list>
      <ref id="CR1"><label>1.</label><mixed-citation>
        <named-content content-type="citation-string">A tagged reference.
        </named-content>
        <ext-link ext-link-type="doi" xlink:href="10.1103/PhysRevLett.116.061102"/>
        <ext-link ext-link-type="pmid" xlink:href="26918975"/>
      </mixed-citation></ref>
      <ref id="CR2"><label>2.</label><mixed-citation>
        <named-content content-type="citation-string">Untagged,
        doi: 10.1000/example.2024.</named-content>
      </mixed-citation></ref>
      <ref id="CR3"><label>3.</label><mixed-citation>
        <named-content content-type="citation-string">No identifier at all.
        </named-content>
      </mixed-citation></ref>
    </ref-list>
  </back>
</article>"""

TEI = """<?xml version="1.0"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
 <text><back><div type="references"><listBibl>
  <biblStruct xml:id="b0"><monogr>
    <title/>
    <author><persName>
      <forename type="first">Jimmy</forename><surname>Lei Ba</surname>
    </persName></author>
    <idno type="arXiv">arXiv:1607.06450</idno>
    <imprint><date type="published" when="2016">2016</date></imprint>
  </monogr><note type="report_type">Layer normalization</note></biblStruct>
  <biblStruct xml:id="b1">
    <analytic><title level="a">An article title</title></analytic>
    <monogr><title level="j">A journal</title>
      <idno type="DOI">10.1000/tei.example</idno>
      <imprint><date when="2021-03-01">2021</date></imprint>
    </monogr>
  </biblStruct>
 </listBibl></div></back></text>
</TEI>"""


def test_publisher_tagged_identifiers_are_read_directly():
    first = from_jats(JATS)[0]

    assert first.doi == "10.1103/PhysRevLett.116.061102"
    assert first.pmid == "26918975"
    assert first.identifier == "doi:10.1103/physrevlett.116.061102"


def test_a_doi_only_in_the_citation_text_is_still_recovered():
    second = from_jats(JATS)[1]

    assert second.doi == "10.1000/example.2024"


def test_a_reference_with_no_identifier_is_kept_but_not_matchable():
    # Kept because it is still evidence of what a paper drew on; not matchable
    # because titles collide and journal abbreviations vary.
    third = from_jats(JATS)[2]

    assert third.identifier is None
    assert third.resolvable is None
    assert third.raw is not None


def test_grobid_recovers_an_arxiv_reference():
    first = from_tei(TEI)[0]

    assert first.arxiv == "1607.06450"
    assert first.identifier == "arXiv:1607.06450"
    # Resolvable through the DOI arXiv mints, like any other arXiv reference.
    assert first.resolvable == "10.48550/arXiv.1607.06450"
    assert first.authors == ("Jimmy Lei Ba",)
    assert first.year == 2016


def test_grobid_prefers_the_article_title_over_the_journal():
    second = from_tei(TEI)[1]

    assert second.title == "An article title"
    assert second.doi == "10.1000/tei.example"
    assert second.year == 2021


def test_a_doi_is_normalised_for_matching_but_kept_as_written():
    first = from_jats(JATS)[0]

    # Case is preserved on the value, folded only in the match key, because a
    # DOI is case-insensitive but publishers print mixed case.
    assert "PhysRevLett" in first.doi
    assert first.identifier == first.identifier.lower()


def test_the_right_parser_is_chosen_by_format():
    assert len(parse(TEI, "grobid")) == 2
    assert len(parse(JATS, "jats")) == 3
    assert len(parse(JATS.encode(), "jats")) == 3


def test_an_unparseable_document_yields_nothing_rather_than_failing():
    # One malformed document must not stop a run over hundreds.
    assert parse("<not xml", "jats") == []
