# Roadmap

The guiding constraint: **do not start with Kubernetes, NATS, OpenSearch, Temporal, Qdrant and 20
microservices simultaneously.**

## Phase 1 — Core system

```
                 EUREPRAXIS
              ┌──────┴──────┐
           Rust           Python
              │             │
             CLI         FastAPI
              └──────┬──────┘
                  FastMCP
                     │
             Research Agent
        ┌────────────┼────────────┐
     MongoDB       Qdrant       Redis
        └──────┬─────┘
           S3 / MinIO
               │
        PDFs / Documents
```

End-to-end prototype slice:

```
Telegram → Paper resolver → PubMed/PMC/Crossref/OpenAlex → GROBID
  → Evidence extraction → Research-gap detection → Terminal report
```

## Phase 2 — Structure and retrieval depth

GROBID + OpenSearch + a real citation graph.

Full text arrives two ways, and they are not equivalent. Europe PMC serves
publisher-authored JATS, whose sections are reliable but which carries no page
numbers. A PDF run through GROBID yields page-level coordinates but a
reconstructed structure. Passages record which parser produced them, so a
consumer can tell an absent page from a failed one.

## Phase 3 — Durable workflows

Temporal + distributed workers.

> **Priority correction.** Temporal belongs *higher* than its original placement. Eurepraxis has inherently
> long-running, failure-prone workflows — retrieving dozens of papers, parsing them, calling multiple APIs,
> retrying rate limits, running LLM analysis, generating reports. A durable workflow engine is far more
> valuable than prematurely adopting Bazel. Move it forward as soon as the Phase 1 slice runs end to end.

A research investigation may take minutes, hours, days or weeks:

```
StartResearch() → ResolvePaper() → RetrieveFullText() → SearchPubMed()
  → SearchScienceDirect() → SearchWeb() → Deduplicate() → AnalyzeEvidence()
  → IdentifyGaps() → GenerateProblems() → GenerateHypotheses() → Validate()
  → GenerateReport()
```

A FastAPI request cannot sit open for three hours. Temporal lets the workflow pause, retry, resume and
survive service failures.

## Phase 4 — Domain specialists

Specialized scientific/bioinformatics agents.

## Phase 5 — Autonomy

Autonomous hypothesis and experiment planning.
