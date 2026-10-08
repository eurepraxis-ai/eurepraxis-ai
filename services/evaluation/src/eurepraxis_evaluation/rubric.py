"""What each kind of output is judged on.

The pipeline already checks its own internal consistency: quotes are verbatim,
gaps cite grounds, chains resolve. None of that measures whether a claim says
what the paper meant, or whether a gap is one a researcher would act on. Those
are the questions here, and only a person can answer them.

Every rubric has an "unclear" verdict. A reviewer forced to choose between
right and wrong will pick one, and a measurement built on coerced judgements is
worse than a smaller one that admits its uncertainty.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Verdict:
    name: str
    meaning: str
    #: Whether this verdict counts the item as having done its job.
    good: bool


@dataclass(frozen=True, slots=True)
class Rubric:
    kind: str
    question: str
    verdicts: tuple[Verdict, ...]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(v.name for v in self.verdicts)

    def is_good(self, verdict: str) -> bool | None:
        """True, False, or None when the reviewer could not tell."""
        for candidate in self.verdicts:
            if candidate.name == verdict:
                return candidate.good if candidate.name != "unclear" else None
        return None


CLAIM = Rubric(
    kind="claim",
    question="Does the claim accurately state what the quoted passage says?",
    verdicts=(
        Verdict("faithful", "states what the passage states, no more", True),
        Verdict("overreaching", "goes beyond what the passage supports", False),
        Verdict("distorted", "misrepresents what the passage says", False),
        Verdict("trivial", "accurate but not worth extracting", False),
        Verdict("unclear", "cannot tell from what is shown", False),
    ),
)

FINDING = Rubric(
    kind="finding",
    question="Do the supporting claims actually establish this finding?",
    verdicts=(
        Verdict("holds", "the claims support it as stated", True),
        Verdict("overstated", "true in a narrower form than stated", False),
        Verdict("unsupported", "the claims do not establish it", False),
        Verdict("not-a-finding", "about the studies, not the subject", False),
        Verdict("unclear", "cannot tell from what is shown", False),
    ),
)

GAP = Rubric(
    kind="gap",
    question="Is this a gap a researcher would act on?",
    verdicts=(
        Verdict("useful", "a real opening, worth pursuing", True),
        # The category that measures the concern this harness exists for: a
        # paper saying "further studies are needed" and the system repeating it
        # is aggregation, not discovery, and should not be counted as discovery.
        Verdict("restatement", "repeats what a paper already asked for", False),
        Verdict("unfounded", "not supported by the limitations cited", False),
        Verdict("known", "already answered elsewhere in the literature", False),
        Verdict("unclear", "cannot tell from what is shown", False),
    ),
)

PROBLEM = Rubric(
    kind="problem",
    question="Is this a question a researcher could act on, given the gap shown?",
    verdicts=(
        Verdict("actionable", "a real question, grounded in the gap", True),
        Verdict("restatement", "repeats the gap without asking anything further", False),
        Verdict("unfounded", "does not follow from the gap shown", False),
        Verdict("unclear", "cannot tell from what is shown", False),
    ),
)

HYPOTHESIS = Rubric(
    kind="hypothesis",
    question="Is this hypothesis falsifiable, and distinct from the finding it rests on?",
    verdicts=(
        Verdict("falsifiable", "names what would show it is wrong", True),
        Verdict("not-falsifiable", "no observation would decide it", False),
        Verdict("restates-finding", "repeats a finding instead of proposing one", False),
        Verdict("unclear", "cannot tell from what is shown", False),
    ),
)

EXPERIMENT = Rubric(
    kind="experiment",
    question="Would this design actually test the hypothesis it cites?",
    verdicts=(
        Verdict("would-test", "the procedure could decide the hypothesis", True),
        Verdict("misses-hypothesis", "the procedure does not bear on it", False),
        Verdict("not-a-procedure", "too vague to carry out", False),
        Verdict("unclear", "cannot tell from what is shown", False),
    ),
)

RUBRICS = {r.kind: r for r in (CLAIM, FINDING, GAP, PROBLEM, HYPOTHESIS, EXPERIMENT)}
