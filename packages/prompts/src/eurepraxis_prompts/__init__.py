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

FIND_CONTRADICTIONS = Prompt(
    name="find_contradictions",
    version="0.1.0",
    template=(
        "Compare the following claims drawn from different papers. Identify "
        "pairs that contradict, qualify, or are inconclusive with respect to "
        "one another. Cite claim ids.\n\n{claims}"
    ),
)

IDENTIFY_GAPS = Prompt(
    name="identify_gaps",
    version="0.1.0",
    template=(
        "Given these findings and their stated limitations, identify what the "
        "literature does not yet establish. Ground each gap in the limitation "
        "ids it follows from.\n\nFindings:\n{findings}\n\nLimitations:\n{limitations}"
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
    "FIND_CONTRADICTIONS",
    "GENERATE_HYPOTHESES",
    "IDENTIFY_GAPS",
    "Prompt",
]
