"""A finding claims more than any single paper does, so what it rests on — and
how independent that support really is — has to be exact."""

from __future__ import annotations

from eurepraxis_research.findings import (
    MIN_PAPERS,
    Cluster,
    assess_independence,
    build_prompt,
    cluster,
    verify,
)


def claim(id_: str, paper: str, statement: str = "x") -> dict:
    return {"_id": id_, "paper_id": paper, "statement": statement}


def relation(a: str, b: str) -> dict:
    return {"_id": f"{a}::{b}", "claim_a": a, "claim_b": b, "stance": "supports"}


CLAIMS = {
    "a": claim("a", "p1", "Hydroxyurea raises fetal hemoglobin."),
    "b": claim("b", "p2", "HbF rises under hydroxyurea therapy."),
    "c": claim("c", "p3", "Hydroxyurea induces HbF."),
    "d": claim("d", "p1", "A second claim from the same paper."),
}


def test_agreement_is_transitive_across_pairs_never_compared():
    # Retrieval only ever proposes some pairs. If A agrees with B and B with C,
    # the three describe one finding even though A and C were never judged.
    clusters = cluster([relation("a", "b"), relation("b", "c")], CLAIMS)

    assert len(clusters) == 1
    assert {c["_id"] for c in clusters[0].claims} == {"a", "b", "c"}
    assert clusters[0].paper_ids == {"p1", "p2", "p3"}


def test_one_paper_agreeing_with_itself_is_not_a_finding():
    # However many times a paper repeats itself, it is still one paper.
    clusters = cluster([relation("a", "d")], CLAIMS)

    assert clusters == []
    assert MIN_PAPERS == 2


def test_a_cluster_key_is_stable_regardless_of_claim_order():
    forward = Cluster(claims=[CLAIMS["a"], CLAIMS["b"]])
    reversed_ = Cluster(claims=[CLAIMS["b"], CLAIMS["a"]])

    assert forward.key == reversed_.key


def test_papers_sharing_an_author_are_not_independent_witnesses():
    """Three papers by the same group are not three confirmations, and counting
    them as such overstates what the literature establishes."""
    papers = [
        {"_id": "p1", "authors": ["Adekile A", "Mbanefo E"]},
        {"_id": "p2", "authors": ["Adekile A", "Otieno K"]},
        {"_id": "p3", "authors": ["Nkosi T"]},
    ]

    independence = assess_independence(papers)

    assert independence.papers == 3
    assert independence.shared_authors == ["Adekile A"]
    assert not independence.independent
    assert "1 author(s) appearing in more than one" in independence.describe()


def test_genuinely_separate_papers_are_reported_as_independent():
    papers = [
        {"_id": "p1", "authors": ["Adekile A"]},
        {"_id": "p2", "authors": ["Nkosi T"]},
    ]

    independence = assess_independence(papers)

    assert independence.independent
    assert independence.describe() == "2 papers, no shared authors"


def test_an_author_repeated_within_one_paper_is_not_an_overlap():
    papers = [{"_id": "p1", "authors": ["A", "A"]}, {"_id": "p2", "authors": ["B"]}]

    assert assess_independence(papers).independent


def test_unstated_agreement_is_read_as_partial():
    # The weaker reading, since overstating agreement is the costlier error.
    assert verify({"finding": "x"})["agreement"] == "partial"
    assert verify({"finding": "x", "agreement": "nonsense"})["agreement"] == "partial"
    assert verify({"finding": "x", "agreement": "full"})["agreement"] == "full"


def test_dissent_is_preserved_rather_than_folded_into_the_finding():
    result = verify({"finding": "x", "dissent": "one paper reports no effect"})

    assert result["dissent"] == "one paper reports no effect"


def test_a_synthesis_that_says_nothing_is_rejected():
    assert verify({"finding": "   "}) is None
    assert verify({}) is None


def test_declining_to_call_something_a_finding_is_accepted():
    # Claims about how studies were run cluster as readily as claims about the
    # subject. "Several papers used a retrospective design" is not a finding
    # about a disease, and the synthesiser must be able to say so.
    assert verify({"finding": None}) is None
    assert verify({"finding": "null"}) is None


def test_the_prompt_carries_every_statement_in_the_cluster():
    prompt = build_prompt(Cluster(claims=[CLAIMS["a"], CLAIMS["b"]]))

    assert "Hydroxyurea raises fetal hemoglobin." in prompt
    assert "HbF rises under hydroxyurea therapy." in prompt
