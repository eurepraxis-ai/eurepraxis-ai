# Domain Model

## The central refusal

Eurepraxis must **not** be modelled as:

```
Paper → Summary
```

That produces a research chatbot. The whole value of the system is in the chain between a source document
and a testable hypothesis, and that chain must be **structured data, not generated prose**.

---

## 1. The evidence chain

`Evidence` is the central domain object.

```
Source
   ↓
Document
   ↓
Passage
   ↓
Claim
   ↓
Evidence
   ↓
Finding
   ↓
Research Gap
   ↓
Problem
   ↓
Hypothesis
   ↓
Experiment
```

Concretely, each link is addressable:

```
Paper A
  └── Passage #182
        └── Claim C17
              └── Evidence E32
                    └── supports Finding F8
```

So a report can answer *"Why did Eurepraxis identify this as a research gap?"* by traversing the chain.
That traversal is the differentiator.

## 2. Paper-centric view

```
Paper
 ├── Claim
 │    └── Evidence
 ├── Finding
 ├── Method
 ├── Limitation
 └── Citation
       ▼
     Paper
```

## 3. Discovery view — how a gap becomes an experiment

```
Finding → Limitation → Gap → Problem → Existing solution
       → Unresolved limitation → Hypothesis → Experiment
```

## 4. Aggregate

```
ResearchProject
      ├── Papers
      ├── Evidence
      ├── Findings
      ├── Gaps
      ├── Problems
      ├── Hypotheses
      └── Experiments
```

MongoDB suits these heterogeneous entities well.

---

## 5. Provenance is first-class

Every important AI-generated statement must be traceable to a location in a source:

```json
{
  "claim": "Gene X is associated with phenotype Y",
  "source": "PMID:12345678",
  "location": { "section": "Results", "page": 7 },
  "evidence_type": "experimental",
  "confidence": 0.94
}
```

## 6. Epistemic status

Every statement carries its status, so the system never blurs what is known into what is proposed:

| Status | Meaning |
|---|---|
| `[EVIDENCE]` | Directly extracted from a source passage |
| `[ESTABLISHED FINDING]` | Corroborated across sources |
| `[INFERENCE]` | Derived by the system from evidence |
| `[HYPOTHESIS]` | Proposed, testable, unverified |
| `[PROPOSAL]` | Suggested research direction |

This is essential once the system produces genuinely novel research ideas — a reader must be able to see at
a glance which claims are grounded and which are speculative.

---

## 7. Domain events

A research investigation is a workflow. Each stage emits an event:

```
PaperReceived → PaperResolved → DocumentRetrieved → DocumentParsed
  → EvidenceExtracted → RelatedLiteratureFound → ResearchGapsIdentified
  → ProblemsExtracted → HypothesesGenerated → ReportGenerated
```

```json
{
  "event": "ResearchGapIdentified",
  "research_id": "...",
  "gap_id": "...",
  "timestamp": "...",
  "source_ids": []
}
```

Workers subscribe rather than being called directly.

---

## 8. Normalized source schema

Every connector — Telegram, PubMed, PMC, NCBI, ScienceDirect, Crossref, OpenAlex, arXiv, Semantic Scholar,
news, web — normalizes into:

```
Source · Paper · Author · Publication · Document · Citation
```
