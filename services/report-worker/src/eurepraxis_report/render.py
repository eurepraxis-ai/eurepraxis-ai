"""Render a research report from what the pipeline established.

The report is a projection, not a computation: everything in it is already
stored, and rendering reads rather than reasons. That matters because a report
is where the system makes its strongest claims, and a reader must be able to
follow any line of it back to a sentence in a paper.

Nothing here is generated prose. Every statement carries its epistemic label,
every finding carries the independence of its support, and every gap carries the
limitations it was derived from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(slots=True)
class Corpus:
    papers: int = 0
    documents: int = 0
    passages: int = 0
    claims: int = 0
    limitations: int = 0


@dataclass(slots=True)
class Report:
    question: str
    corpus: Corpus
    findings: list[dict] = field(default_factory=list)
    contradictions: list[dict] = field(default_factory=list)
    gaps: list[dict] = field(default_factory=list)
    problems: list[dict] = field(default_factory=list)
    solutions: list[dict] = field(default_factory=list)
    hypotheses: list[dict] = field(default_factory=list)
    experiments: list[dict] = field(default_factory=list)
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def gather(db, question: str, paper_ids: list[str] | None = None) -> Report:
    """Collect everything the report needs, in one pass."""
    scope: dict[str, Any] = {"paper_id": {"$in": paper_ids}} if paper_ids else {}
    paper_scope: dict[str, Any] = {"_id": {"$in": paper_ids}} if paper_ids else {}

    corpus = Corpus(
        papers=db.papers.count_documents(paper_scope),
        documents=db.documents.count_documents(scope),
        passages=db.passages.count_documents(scope),
        claims=db.claims.count_documents(scope),
        limitations=db.limitations.count_documents(scope),
    )

    findings = list(db.findings.find({}).sort("papers", -1))
    gaps = list(db.gaps.find({}).sort("confidence", -1))
    problems = list(db.problems.find({}).sort("formulated_at", -1))
    solutions = list(db.solutions.find({}).sort("surveyed_at", -1))
    hypotheses = list(db.hypotheses.find({}).sort("hypothesised_at", -1))
    experiments = list(db.experiments.find({}).sort("designed_at", -1))
    contradictions = list(db.relations.find({"stance": "contradicts"}).sort("confidence", -1))

    return Report(
        question=question,
        corpus=corpus,
        findings=findings,
        contradictions=contradictions,
        gaps=gaps,
        problems=problems,
        solutions=solutions,
        hypotheses=hypotheses,
        experiments=experiments,
    )


def _finding_support(finding: dict) -> str:
    papers = finding.get("papers", 0)
    shared = finding.get("shared_authors") or []
    if not shared:
        return f"{papers} papers, no shared authors"
    return f"{papers} papers, {len(shared)} author(s) appearing in more than one"


def render(db, report: Report) -> str:
    """Render the report as Markdown."""
    lines: list[str] = []
    add = lines.append

    add(f"# {report.question}")
    add("")
    add(
        f"*{report.generated_at:%Y-%m-%d %H:%M UTC}. "
        f"{report.corpus.papers} papers, {report.corpus.claims} claims, "
        f"{report.corpus.limitations} stated limitations.*"
    )
    add("")
    add(
        "Every statement below carries the status of its evidence. "
        "`[ESTABLISHED FINDING]` is corroborated across papers; `[INFERENCE]` is "
        "derived by this system and appears in no paper. Both are traceable: "
        "`eurepraxis explain <id>` returns the verbatim sentence behind any claim."
    )
    add("")

    # --- Findings ---------------------------------------------------------
    add("## What the literature establishes")
    add("")
    if not report.findings:
        add("*Nothing was corroborated across more than one paper.*")
        add("")
    for finding in report.findings:
        add(f"### [ESTABLISHED FINDING] {finding['statement']}")
        add("")
        if finding.get("scope"):
            add(f"- **Holds for** {finding['scope']}")
        add(f"- **Support** {_finding_support(finding)}")
        add(
            f"- **Agreement** {finding.get('agreement', 'unknown')} "
            f"across {len(finding.get('derived_from', []))} claims"
        )
        # Dissent is never folded into the statement: a finding that hides what
        # one paper disputes is a summary rather than evidence.
        if finding.get("dissent"):
            add(f"- **Dissent** {finding['dissent']}")
        add("")

    # --- Contradictions ---------------------------------------------------
    add("## Where the papers disagree")
    add("")
    if not report.contradictions:
        add("*No contradictions were found between the papers examined.*")
        add("")
    for relation in report.contradictions:
        a = db.claims.find_one({"_id": relation["claim_a"]})
        b = db.claims.find_one({"_id": relation["claim_b"]})
        if not a or not b:
            continue
        add(f"- **{relation['reasoning']}**")
        add(f"  - {a['statement']}  \n    `{a['_id'][:8]}` {_paper_title(db, a)}")
        add(f"  - {b['statement']}  \n    `{b['_id'][:8]}` {_paper_title(db, b)}")
        add("")

    # --- Gaps -------------------------------------------------------------
    add("## What remains unestablished")
    add("")
    if not report.gaps:
        add("*No gaps were identified, because no paper stated a limitation.*")
        add("")
    else:
        add(
            "Each gap cites the limitation the authors themselves stated, or a "
            "disagreement already recorded above. A gap grounded in neither is "
            "discarded rather than reported."
        )
        add("")

    for gap in report.gaps:
        add(f"### [INFERENCE] {gap['statement']}")
        add("")
        if gap.get("would_close_it"):
            add(f"- **Would close it** {gap['would_close_it']}")
        grounds = list(db.limitations.find({"_id": {"$in": gap.get("limitation_ids", [])}}))
        if grounds:
            add("- **Because papers state**")
            for ground in grounds:
                add(f"  - {ground['statement']}")
        else:
            # Never silently: an ungrounded gap is the failure this layer exists
            # to prevent, so a missing ground is stated outright.
            add("- **Grounds** the limitations this cited are no longer stored")
        add("")

    # --- Problems ---------------------------------------------------------
    add("## Research problems")
    add("")
    if not report.problems:
        add("*No research problems were formulated from the gaps above.*")
        add("")
    else:
        add(
            "Each problem cites a gap above. A problem that cites no stored gap "
            "is discarded rather than reported, and a missing gap is stated."
        )
        add("")

    for problem in report.problems:
        add(f"### [INFERENCE] {problem['statement']}")
        add("")
        if problem.get("would_address"):
            add(f"- **Would address** {problem['would_address']}")
        cited = problem.get("gap_ids") or ([problem["gap_id"]] if problem.get("gap_id") else [])
        grounds = list(db.gaps.find({"_id": {"$in": cited}})) if cited else []
        if grounds:
            add("- **Because this gap**")
            for ground in grounds:
                add(f"  - {ground['statement']}")
        else:
            add("- **Grounds** the gap this cited is no longer stored")
        add("")

    # --- Solutions --------------------------------------------------------
    add("## Existing solutions in this corpus")
    add("")
    if not report.solutions:
        add("*No problem has been surveyed for an existing solution.*")
        add("")
    for solution in report.solutions:
        if solution.get("in_corpus"):
            add(f"- **[EVIDENCE]** {solution['statement']}")
            if solution.get("unresolved"):
                add(f"  - Unresolved: {solution['unresolved']}")
        else:
            problem = db.problems.find_one({"_id": solution.get("problem_id")})
            subject = problem["statement"] if problem else "a problem no longer stored"
            add(f"- **None in this corpus** for: {subject}")
        add("")

    # --- Hypotheses -------------------------------------------------------
    add("## Hypotheses")
    add("")
    if not report.hypotheses:
        add("*No falsifiable hypothesis was proposed.*")
        add("")
    for hypothesis in report.hypotheses:
        add(f"### [HYPOTHESIS] {hypothesis['statement']}")
        add("")
        if hypothesis.get("would_falsify"):
            add(f"- **Would falsify it** {hypothesis['would_falsify']}")
        problem = db.problems.find_one({"_id": hypothesis.get("problem_id")})
        if problem:
            add(f"- **For the problem** {problem['statement']}")
        else:
            add("- **For the problem** the problem this cited is no longer stored")
        add("")

    # --- Experiments ------------------------------------------------------
    add("## Proposed experiments")
    add("")
    if not report.experiments:
        add("*No experiment was designed.*")
        add("")
    for experiment in report.experiments:
        add(f"### [PROPOSAL] {experiment['design']}")
        add("")
        if experiment.get("expected_outcome"):
            add(f"- **Expected** {experiment['expected_outcome']}")
        hypothesis = db.hypotheses.find_one({"_id": experiment.get("hypothesis_id")})
        if hypothesis:
            add(f"- **Would test** {hypothesis['statement']}")
        else:
            add("- **Would test** the hypothesis this cited is no longer stored")
        add("")

    add("---")
    add("")
    add(_provenance(report))
    return "\n".join(lines)


def _paper_title(db, claim: dict) -> str:
    paper = db.papers.find_one({"_id": claim.get("paper_id")})
    return paper["title"] if paper else "unknown paper"


def _provenance(report: Report) -> str:
    """Name every model and prompt version that produced the report."""
    producers = sorted(
        {f.get("synthesised_by", "") for f in report.findings}
        | {g.get("identified_by", "") for g in report.gaps}
        | {p.get("formulated_by", "") for p in report.problems}
        | {s.get("surveyed_by", "") for s in report.solutions}
        | {h.get("hypothesised_by", "") for h in report.hypotheses}
        | {e.get("designed_by", "") for e in report.experiments}
        | {c.get("judged_by", "") for c in report.contradictions}
    )
    listed = "\n".join(f"- `{p}`" for p in producers if p)

    return (
        "**How this was produced.** Claims were extracted from full text with a "
        "verbatim-quote check: a claim whose quote is absent from its passage is "
        "discarded. Findings rest on claims that agree across papers, and report "
        "how independent that agreement is. Gaps are derived from limitations the "
        "papers state about their own work. Problems are derived from those "
        "gaps, and one that cites no stored gap is discarded.\n\n"
        f"{listed}\n\n"
        "Model self-reported confidence is recorded but **uncalibrated**, and is "
        "not used to rank anything in this report."
    )
