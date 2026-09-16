"""The evidence chain must be traversable, because that traversal is what
answers "Why did Eurepraxis propose this research problem?"."""

from __future__ import annotations

from uuid import uuid4

from eurepraxis_schemas import (
    Claim,
    EpistemicStatus,
    Evidence,
    Finding,
    Hypothesis,
    Limitation,
    Location,
    Problem,
    Provenance,
    ResearchGap,
    Stance,
    trace,
)


def build_chain():
    """Passage -> Claim -> Evidence -> Finding -> Limitation -> Gap -> Problem -> Hypothesis."""
    passage_id = uuid4()
    provenance = Provenance(
        source="PMID:12345678",
        location=Location(section="Results", page=7),
        evidence_type="experimental",
        confidence=0.94,
    )

    claim = Claim(
        statement="Gene X is associated with phenotype Y",
        passage_id=passage_id,
        provenance=provenance,
    )
    evidence = Evidence(
        statement="Knockout of X abolished Y in 3 cohorts",
        claim_id=claim.id,
        stance=Stance.SUPPORTS,
        provenance=provenance,
        derived_from=[claim.id],
    )
    finding = Finding(
        statement="X is required for Y",
        evidence_ids=[evidence.id],
        derived_from=[evidence.id],
    )
    limitation = Limitation(
        statement="All cohorts were murine",
        finding_id=finding.id,
        derived_from=[finding.id],
    )
    gap = ResearchGap(
        statement="No human evidence for the X-Y relationship",
        limitation_ids=[limitation.id],
        derived_from=[limitation.id],
    )
    problem = Problem(
        statement="Human relevance of X-Y is unestablished",
        gap_id=gap.id,
        derived_from=[gap.id],
    )
    hypothesis = Hypothesis(
        statement="X regulates Y in human primary cells",
        problem_id=problem.id,
        derived_from=[problem.id],
    )

    nodes = {n.id: n for n in (claim, evidence, finding, limitation, gap, problem, hypothesis)}
    return nodes, hypothesis, claim


def test_hypothesis_traces_back_to_its_source_claim():
    nodes, hypothesis, claim = build_chain()

    ancestry = trace(hypothesis.id, nodes)

    assert ancestry[0].id == hypothesis.id
    assert claim.id in {node.id for node in ancestry}
    assert len(ancestry) == 7


def test_trace_tolerates_cycles_and_missing_nodes():
    a = ResearchGap(statement="a", derived_from=[])
    b = Problem(statement="b", gap_id=a.id, derived_from=[a.id, uuid4()])
    a.derived_from = [b.id]

    ancestry = trace(b.id, {a.id: a, b.id: b})

    assert {node.id for node in ancestry} == {a.id, b.id}


def test_epistemic_status_separates_grounded_from_speculative():
    _, hypothesis, claim = build_chain()

    assert claim.status.is_grounded
    assert not hypothesis.status.is_grounded
    assert claim.render().startswith("[EVIDENCE]")
    assert hypothesis.render().startswith("[HYPOTHESIS]")
    assert EpistemicStatus.ESTABLISHED_FINDING.label == "[ESTABLISHED FINDING]"


def test_provenance_pins_a_claim_to_a_location():
    _, _, claim = build_chain()

    assert claim.provenance.source == "PMID:12345678"
    assert claim.provenance.location.section == "Results"
    assert claim.provenance.location.page == 7
