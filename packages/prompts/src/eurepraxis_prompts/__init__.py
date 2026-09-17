"""Versioned prompt templates for scientific tasks.

Prompts are treated as versioned artifacts, not inline strings, so that a
report can record which prompt version produced a given statement. That is part
of the provenance chain, not a convenience.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Prompt:
    name: str
    version: str
    template: str
    tier: str = "strong"

    def render(self, **kwargs: object) -> str:
        return self.template.format(**kwargs)

    @property
    def ref(self) -> str:
        """Identifier recorded in `Provenance.extracted_by`."""
        return f"{self.name}@{self.version}"


EXTRACT_CLAIMS = Prompt(
    name="extract_claims",
    version="0.2.0",
    tier="cheap",
    template=(
        "You are extracting the assertions a scientific paper makes, for a system "
        "that must be able to show a reader exactly where each one came from.\n\n"
        "For each numbered passage below, extract the assertions it states. "
        "Return JSON and nothing else:\n\n"
        '{{"claims": [{{"passage": <number>, "claim": "<the assertion, in your own '
        'words, as one sentence>", "quote": "<the exact substring of the passage '
        'that states it, copied verbatim>", "evidence_type": "experimental" | '
        '"observational" | "computational" | "review" | "theoretical" | null, '
        '"confidence": <0.0-1.0>}}]}}\n\n'
        "Rules:\n"
        "- `quote` MUST be copied character-for-character from the passage. It is "
        "checked, and a claim whose quote is not found is discarded.\n"
        "- Do not infer, generalise or add anything the passage does not state.\n"
        "- A passage that asserts nothing (a heading, a figure caption, a pointer "
        "to another section) is simply omitted. Extracting nothing is a correct "
        "answer.\n"
        "- `confidence` is how clearly the passage states the assertion, not how "
        "true you believe it is.\n\n"
        "Passages:\n{passages}"
    ),
)

EXTRACT_LIMITATIONS = Prompt(
    name="extract_limitations",
    version="0.1.0",
    tier="cheap",
    template=(
        "You are extracting the limitations a scientific paper states about its "
        "own work, for a system that reports what the literature has not yet "
        "established.\n\n"
        "For each numbered passage below, extract the limitations it states. "
        "Return JSON and nothing else:\n\n"
        '{{"claims": [{{"passage": <number>, "claim": "<the limitation, as one '
        'sentence>", "quote": "<the exact substring of the passage that states '
        'it, copied verbatim>", "evidence_type": null, "confidence": '
        "<0.0-1.0>}}]}}\n\n"
        "A limitation is something the authors say constrains what their work "
        "shows: a small or single-centre sample, a short follow-up, a "
        "retrospective design, missing data, a population studied, a measure "
        "not taken, confounders not controlled, or a question left open.\n\n"
        "Rules:\n"
        "- `quote` MUST be copied character-for-character from the passage. It "
        "is checked, and a limitation whose quote is not found is discarded.\n"
        "- Extract only limitations the authors state about THEIR OWN work. A "
        "criticism of prior literature is not one.\n"
        "- Most passages state no limitation. Extracting nothing is the "
        "expected answer, not a failure.\n"
        "- Do not infer a limitation the passage does not state.\n\n"
        "Passages:\n{passages}"
    ),
)

FIND_CONTRADICTIONS = Prompt(
    name="find_contradictions",
    version="0.2.0",
    template=(
        "You are comparing claims drawn from different scientific papers, for a "
        "system that reports disagreements in the literature to researchers.\n\n"
        "For each numbered pair below, judge how claim A relates to claim B. "
        "Return JSON and nothing else:\n\n"
        '{{"judgements": [{{"pair": <number>, "stance": "contradicts" | '
        '"supports" | "qualifies" | "unrelated", "reasoning": "<one sentence, '
        'naming what specifically differs or agrees>", "confidence": '
        "<0.0-1.0>}}]}}\n\n"
        "Definitions:\n"
        "- contradicts: both cannot hold as stated, on the same population, "
        "measure or condition.\n"
        "- supports: they assert the same thing, or one is direct evidence for "
        "the other.\n"
        "- qualifies: compatible, but one narrows, bounds or conditions the "
        "other.\n"
        "- unrelated: they concern the same topic but say nothing about one "
        "another.\n\n"
        "Rules:\n"
        "- These pairs were retrieved by similarity, so MOST ARE UNRELATED. "
        "Saying so is the expected answer, not a failure.\n"
        "- Differing populations, doses, timeframes or outcome measures are not "
        "a contradiction. Two studies reporting different numbers for different "
        "cohorts simply differ.\n"
        "- Judge only what the claims state. Do not use outside knowledge.\n"
        "- Every pair must receive exactly one judgement.\n\n"
        "Pairs:\n{pairs}"
    ),
)

SYNTHESISE_FINDING = Prompt(
    name="synthesise_finding",
    version="0.2.0",
    template=(
        "Several independent papers assert the statements below, which a "
        "similarity search grouped together as agreeing with one another.\n\n"
        "Write the single claim they jointly establish. Return JSON and nothing "
        "else:\n\n"
        '{{"finding": "<one sentence stating only what ALL of them support>", '
        '"scope": "<the population, condition or measure it holds for, or null '
        'if the statements do not agree on one>", "agreement": "full" | '
        '"partial", "dissent": "<what any statement asserts that the others do '
        'not, or null>"}}\n\n'
        "Rules:\n"
        "- A finding is about the SUBJECT STUDIED, not about the studies. If "
        "the statements describe how research was conducted — design, sampling, "
        "recruitment, cohort composition, statistical methods, what a paper "
        "reports or declares — return `null` for `finding`. Several papers "
        "using a retrospective design is not a finding about the disease.\n"
        "- State only what the statements jointly support. Do not generalise "
        "beyond them, and do not add anything from outside knowledge.\n"
        "- If they agree loosely but differ on population, dose, timeframe or "
        'measure, say so: agreement is "partial" and `scope` names the '
        "narrowest ground they share.\n"
        "- If one statement asserts something the others do not, record it in "
        "`dissent` rather than folding it into the finding.\n\n"
        "Statements:\n{statements}"
    ),
)

IDENTIFY_GAPS = Prompt(
    name="identify_gaps",
    version="0.2.0",
    template=(
        "You are identifying what the literature has NOT established, for "
        "researchers deciding what to work on next.\n\n"
        "Below is a finding several papers support, the limitations those same "
        "papers state about their own work, and any disagreements between "
        "them.\n\n"
        "Return JSON and nothing else:\n\n"
        '{{"gaps": [{{"gap": "<what remains unestablished, as one sentence>", '
        '"follows_from": [<the numbers of the limitations this follows from>], '
        '"would_close_it": "<what evidence would settle it>", "confidence": '
        "<0.0-1.0>}}]}}\n\n"
        "Rules:\n"
        "- Every gap MUST follow from a numbered limitation or disagreement "
        "below, and `follows_from` must cite them. A gap you cannot ground in "
        "one of them does not belong here, however plausible.\n"
        '- Do not restate a limitation as a gap. "The sample was small" is a '
        'limitation; "whether the effect holds in larger cohorts is '
        'unestablished" is the gap it implies.\n'
        "- Do not propose a gap the finding itself already answers.\n"
        "- Prefer few well-grounded gaps to many speculative ones. Returning an "
        "empty list is a correct answer.\n"
        "- `would_close_it` names the evidence needed, not a full study design.\n\n"
        "FINDING:\n{finding}\n\n"
        "STATED LIMITATIONS:\n{limitations}\n\n"
        "DISAGREEMENTS:\n{disagreements}"
    ),
)

GENERATE_HYPOTHESES = Prompt(
    name="generate_hypotheses",
    version="0.1.0",
    template=(
        "For the unresolved problem below, propose testable hypotheses. Each "
        "must be falsifiable and must not restate an existing finding.\n\n"
        "Problem: {problem}\n\nExisting solutions and their unresolved "
        "limitations:\n{existing_solutions}"
    ),
)

__all__ = [
    "EXTRACT_CLAIMS",
    "EXTRACT_LIMITATIONS",
    "SYNTHESISE_FINDING",
    "FIND_CONTRADICTIONS",
    "GENERATE_HYPOTHESES",
    "IDENTIFY_GAPS",
    "Prompt",
]
