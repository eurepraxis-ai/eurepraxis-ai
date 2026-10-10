"""The local lexical index.

No cross-backend score comparison here, unlike the vector tests. FTS5 and
OpenSearch both implement BM25 but on different scales — FTS5 returns a rank
where more negative is better — and their stemmers agree only most of the
time. So these test what the index is for: that a claim sharing real wording
is found, ranked above one that does not, and that the source paper is never
among the answers.
"""

from __future__ import annotations

import pytest
from eurepraxis_store.lexical import LocalLexicalIndex, available, match_query, terms


def _claim(identifier: str, paper: str, statement: str, quote: str = "") -> dict:
    return {"_id": identifier, "paper_id": paper, "statement": statement, "quote": quote}


@pytest.fixture
def index(tmp_path):
    store = LocalLexicalIndex(tmp_path / "lexical.sqlite3")
    yield store
    store.close()


def test_fts5_is_available_in_this_interpreter():
    # If this fails the local tier falls back to vectors alone, which is the
    # same thing the hosted path does when OpenSearch is unreachable.
    assert available() is True


def test_a_claim_sharing_wording_is_found(index):
    index.index(
        [
            _claim("a", "p1", "Hydroxyurea reduced painful crises in children with sickle cell"),
            _claim("b", "p2", "Hydroxyurea lowered the rate of painful crises"),
            _claim("c", "p3", "Gene therapy restored haemoglobin production"),
        ]
    )

    hits = index.neighbours("hydroxyurea reduced painful crises", paper_id=None, limit=10)

    claim_ids = [h["claim_id"] for h in hits]
    assert "a" in claim_ids
    assert "b" in claim_ids
    # Shares no wording, so it should not outrank either of the above.
    if "c" in claim_ids:
        assert claim_ids.index("c") > claim_ids.index("a")


def test_the_source_paper_is_never_returned(index):
    index.index(
        [
            _claim("same", "p1", "Hydroxyurea reduced painful crises"),
            _claim("other", "p2", "Hydroxyurea reduced painful crises"),
        ]
    )

    hits = index.neighbours("hydroxyurea reduced painful crises", paper_id="p1", limit=10)

    assert [h["claim_id"] for h in hits] == ["other"]


def test_the_statement_outweighs_the_quote(index):
    """The quote is the source's own wording. Matching it rewards papers that
    happen to share phrasing; the statement is what the claim asserts."""
    index.index(
        [
            _claim("in_statement", "p1", "hydroxyurea reduced crises", quote="unrelated text"),
            _claim("in_quote", "p2", "unrelated text", quote="hydroxyurea reduced crises"),
        ]
    )

    hits = index.neighbours("hydroxyurea reduced crises", paper_id=None, limit=10)

    assert [h["claim_id"] for h in hits][0] == "in_statement"


def test_verb_forms_match_through_the_stemmer(index):
    index.index([_claim("a", "p1", "Hydroxyurea reduced painful crises")])

    assert index.neighbours("reducing", paper_id=None, limit=5, min_score=0.0)
    assert index.neighbours("reduce", paper_id=None, limit=5, min_score=0.0)


def test_re_indexing_a_claim_does_not_duplicate_it(index):
    """FTS5 has no upsert, so a re-run would otherwise score the same claim
    once per run and crowd out other papers."""
    index.index([_claim("a", "p1", "hydroxyurea reduced crises")])
    index.index([_claim("a", "p1", "hydroxyurea reduced crises")])

    assert index.count() == 1
    hits = index.neighbours("hydroxyurea", paper_id=None, limit=10, min_score=0.0)
    assert [h["claim_id"] for h in hits] == ["a"]


def test_an_updated_claim_is_searchable_by_its_new_wording(index):
    index.index([_claim("a", "p1", "hydroxyurea reduced crises")])
    index.index([_claim("a", "p1", "gene therapy restored haemoglobin")])

    assert index.neighbours("haemoglobin", paper_id=None, limit=5, min_score=0.0)
    assert index.neighbours("hydroxyurea", paper_id=None, limit=5, min_score=0.0) == []


def test_a_write_is_searchable_immediately(index):
    # refresh() is a no-op here, and that has to be true rather than assumed.
    index.index([_claim("a", "p1", "hydroxyurea reduced crises")])
    index.refresh()

    assert index.neighbours("hydroxyurea", paper_id=None, limit=5, min_score=0.0)


def test_the_limit_is_honoured(index):
    index.index([_claim(str(i), f"p{i}", "hydroxyurea reduced crises") for i in range(10)])

    assert len(index.neighbours("hydroxyurea", paper_id=None, limit=3, min_score=0.0)) == 3


def test_an_empty_index_answers_with_nothing(index):
    assert index.neighbours("hydroxyurea", paper_id=None, limit=5) == []


class TestQuerySyntax:
    """A claim statement is user text going into a query language.

    FTS5 MATCH reads AND, OR, NOT, NEAR, `*`, `:`, `-` and quotes as syntax,
    so a statement passed in raw is at best a syntax error and at worst a
    query that means something else.
    """

    def test_operators_in_a_statement_do_not_reach_the_query(self):
        # "and" is a stopword and drops out; "not" is not one, so it survives
        # as an ordinary search term rather than as FTS5's NOT operator.
        assert match_query('hydroxyurea AND NOT "sickle cell"') == (
            '"hydroxyurea" OR "not" OR "sickle" OR "cell"'
        )

    def test_punctuation_and_wildcards_are_stripped(self):
        # Single characters go too: "p" and "0" carry no retrieval signal and
        # match a large share of the corpus.
        assert terms("p<0.05, dose-response*") == ["05", "dose", "response"]

    def test_common_words_are_dropped(self):
        assert terms("the effect of the drug on the patients") == [
            "effect",
            "drug",
            "patients",
        ]

    def test_a_statement_of_nothing_but_operators_searches_for_nothing(self, tmp_path):
        store = LocalLexicalIndex(tmp_path / "l.sqlite3")
        store.index([_claim("a", "p1", "hydroxyurea")])

        # An empty query must return nothing rather than match everything or
        # raise a syntax error out of SQLite.
        assert match_query("AND OR * -") == ""
        assert store.neighbours("* - :", paper_id=None, limit=5) == []
        assert store.neighbours("AND OR", paper_id=None, limit=5) == []
        store.close()

    def test_a_long_statement_does_not_raise(self, tmp_path):
        store = LocalLexicalIndex(tmp_path / "l.sqlite3")
        store.index([_claim("a", "p1", "hydroxyurea reduced crises")])

        text = " ".join(["hydroxyurea reduced painful crises in children"] * 60)
        assert isinstance(store.neighbours(text, paper_id=None, limit=5, min_score=0.0), list)
        store.close()
