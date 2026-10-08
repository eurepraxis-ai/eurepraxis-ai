"""Decide what the corpus most needs next.

Phase 5 asks for autonomous planning. The autonomy worth having is not a model
choosing its own goals: it is the system noticing that twenty-two thousand
claims have no vector, and saying so, before anyone wonders why there are
eleven findings.

The decision is arithmetic over counts, not a model call. That matters for two
reasons. A planner that asks a model what to do next cannot explain itself, and
a planner that cannot explain itself cannot be overruled — and the whole system
is built on being able to ask why. Every action below reports the number that
chose it.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    command: str
    #: How many items this would move. The planner orders by this, weighted.
    pending: int
    reason: str
    #: Cheap work runs before expensive work at equal yield: indexing the whole
    #: corpus costs nothing, embedding it costs an API call per claim.
    cost: str

    @property
    def weight(self) -> float:
        """Pending work, discounted by what it costs to do."""
        discount = {"free": 1.0, "cheap": 0.6, "metered": 0.25}.get(self.cost, 0.5)
        return self.pending * discount


@dataclass(frozen=True, slots=True)
class Survey:
    """What the store holds, as the planner sees it."""

    claims: int = 0
    unindexed: int = 0
    unembedded: int = 0
    #: Searchable claims that appear in no judged relation yet.
    uncompared: int = 0
    unannotated: int = 0
    unextracted_passages: int = 0
    unparsed_documents: int = 0
    supports_unused: int = 0
    findings_without_gaps: int = 0
    gaps_without_problems: int = 0
    problems_without_hypotheses: int = 0
    hypotheses_without_experiments: int = 0
    cited_not_held: int = 0
    pending_leads: int = 0
    judgements: int = 0


def actions(survey: Survey) -> list[Action]:
    """Every action with work waiting, strongest first."""
    found: list[Action] = []

    def add(name, command, pending, reason, cost):
        if pending > 0:
            found.append(Action(name, command, pending, reason, cost))

    add(
        "parse",
        "python -m eurepraxis_document.worker",
        survey.unparsed_documents,
        "documents retrieved but never read",
        "free",
    )
    add(
        "index",
        "python -m eurepraxis_research.lexindex",
        survey.unindexed,
        "claims unreachable by lexical search, which costs nothing per claim",
        "free",
    )
    add(
        "annotate",
        "python -m eurepraxis_research.annotate",
        survey.unannotated,
        "claims not yet linked to the genes and variants they name",
        "free",
    )
    add(
        "extract",
        "python -m eurepraxis_research.worker",
        survey.unextracted_passages,
        "passages read but no claims taken from them",
        "metered",
    )
    add(
        "embed",
        "python -m eurepraxis_research.embed",
        survey.unembedded,
        "claims with no vector, so similarity search cannot reach them",
        "metered",
    )
    add(
        "relate",
        "python -m eurepraxis_research.contradictions",
        survey.uncompared,
        "searchable claims never compared against another paper",
        "metered",
    )
    add(
        "synthesise",
        "python -m eurepraxis_research.synthesise",
        survey.supports_unused,
        "agreements recorded but not yet gathered into findings",
        "metered",
    )
    add(
        "gaps",
        "python -m eurepraxis_research.identify",
        survey.findings_without_gaps,
        "findings whose limitations have not been read for gaps",
        "metered",
    )
    add(
        "problems",
        "python -m eurepraxis_research.formulate",
        survey.gaps_without_problems,
        "gaps not yet stated as problems",
        "metered",
    )
    add(
        "hypotheses",
        "python -m eurepraxis_research.hypotheses",
        survey.problems_without_hypotheses,
        "problems with no hypothesis proposed",
        "metered",
    )
    add(
        "experiments",
        "python -m eurepraxis_research.experiments",
        survey.hypotheses_without_experiments,
        "hypotheses with no design that would test them",
        "metered",
    )
    add(
        "ingest leads",
        "eurepraxis leads ingest",
        survey.pending_leads,
        "references harvested but never resolved",
        "cheap",
    )
    add(
        "expand",
        "python -m eurepraxis_document.graph --expand 25",
        survey.cited_not_held,
        "works this corpus is built on without containing",
        "cheap",
    )

    return sorted(found, key=lambda action: action.weight, reverse=True)


def judgement_warning(survey: Survey) -> str | None:
    """The one thing more work will not fix.

    Raised separately from the ranking because it is not an action the planner
    can take: a person has to judge a sample. Running further stages on top of
    unmeasured output increases how much there is to walk back if it is wrong.
    """
    if survey.judgements:
        return None
    return (
        "Nothing has been judged by a person. Every quality statement about this "
        "corpus is about internal consistency, not whether the output is any good. "
        "Draw a sample with `python -m eurepraxis_evaluation draw`."
    )
