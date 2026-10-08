# Eurepraxis

**Infrastructure that reduces the time between scientific knowledge and new scientific discovery** — by
automatically connecting evidence, contradictions, knowledge gaps, unresolved problems, hypotheses and
experimentally testable research directions.

Eurepraxis is a research operating system, not a RAG chatbot over papers. The difference is architectural:
every claim it makes is traceable to a passage in a source document, and every research gap it proposes can
be explained by traversing an evidence chain.

## The question the system must answer

> *Why did Eurepraxis propose this research problem?*

Ordinary application logging cannot answer that. The evidence model, the research knowledge graph and the
autonomous scientific workflow are the differentiators — not the LLM, and not MCP.

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Stack, language boundary, architectural patterns, tooling decisions |
| [docs/DOMAIN-MODEL.md](docs/DOMAIN-MODEL.md) | The evidence chain, provenance, epistemic status, domain events |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Build phases, from prototype to autonomous hypothesis planning |
| [docs/FUNDING.md](docs/FUNDING.md) | Funding ladder: Zambia → Africa → international, with positioning |
| [docs/source/](docs/source/) | Original working notes these documents were consolidated from |

## Repository layout

```
apps/          api (FastAPI) · mcp (FastMCP) · cli (Rust)
services/      ingestion, crawler (Rust) · document, research, report workers (Python)
packages/      schemas · prompts · research-model
crates/        core · common (shared Rust)
infrastructure/ docker · mongodb · redis · observability
research/      pipelines · experiments · evaluations
docs/          architecture, domain model, roadmap, funding
```

## Getting started

```sh
uv sync                              # Python workspace
cargo build --workspace              # Rust workspace
cp .env.example .env                 # optional; nothing below requires it
```

### Resolve a paper

`resolve` queries Crossref and PubMed in parallel and merges the results. It
needs no credentials and no running containers.

```sh
cargo run -p eurepraxis-cli -- resolve 10.1038/s41586-020-2649-2
```

```
Array programming with NumPy
  Charles R. Harris, K. Jarrod Millman, Stéfan J. van der Walt, ...
  Nature (2020)
  doi:10.1038/s41586-020-2649-2
  sources: doi:10.1038/s41586-020-2649-2, PMID:32939066
```

That last line is the point: the record carries every provider it was seen in,
which is the first link of the evidence chain. Neither provider produced it
alone — Crossref supplied the DOI, venue and full author names, PubMed supplied
the PMID.

Any of these forms work:

```sh
cargo run -p eurepraxis-cli -- resolve https://doi.org/10.1038/s41586-020-2649-2
cargo run -p eurepraxis-cli -- resolve PMID:32015507
cargo run -p eurepraxis-cli -- resolve "Highly accurate protein structure prediction with AlphaFold"
cargo run -p eurepraxis-cli -- resolve 10.1038/s41586-020-2649-2 --json
```

Setting `CROSSREF_MAILTO` reaches Crossref's faster polite pool; `NCBI_API_KEY`
raises the PubMed rate limit from 3 to 10 requests/second. Neither is required.

### Persist to MongoDB

```sh
docker compose up -d mongodb
cargo run -p eurepraxis-cli -- resolve 10.1038/s41586-020-2649-2 --store
```

Papers are keyed on DOI, so resolving the same work twice updates one record
rather than creating two.

### Run an investigation

One command: search, retrieve, parse, extract, embed, relate, synthesise,
find gaps, formulate problems, survey solutions, propose hypotheses, design
experiments, and report.

```sh
docker compose up -d
cargo run -p eurepraxis-cli -- research start "sickle cell disease AND hydroxyurea"
cargo run -p eurepraxis-cli -- research status run-20260917-005909
cargo run -p eurepraxis-cli -- research report run-20260917-005909
```

Each stage is a worker that can also be run alone; this is the sequence that
turns them into one command. Run out of order they fail *silently* rather than
loudly — extraction with nothing parsed, judgement with nothing embedded — which
is the reason the orchestrator exists.

Stages are recorded as they complete, so a run that fails partway can still be
read afterwards:

```
run-20260917-005909  sickle cell disease AND hydroxyurea
status  failed
papers  6

  ok   ingest       6 papers
  ok   parse
  FAIL extract      quota exhausted
```

The sections below describe the same stages run individually.

### Harvest from Telegram

Channels that curate literature are a discovery surface a keyword search cannot
replace: a specialist posting what matters in their field is a stronger signal
than a query over everything.

```sh
uv run python -m eurepraxis_telegram.harvest --login      # once; needs your api_id/api_hash
uv run python -m eurepraxis_telegram.harvest Bioinformatics --limit 200
cargo run -p eurepraxis-cli -- leads list
cargo run -p eurepraxis-cli -- leads ingest
```

The connector decides what a post refers to and stores a *lead*; it does not
resolve or retrieve. Leads enter the corpus by exactly the path a typed
reference does, so a paper found on Telegram is indistinguishable afterwards
from one found by search, provenance included.

Extraction leans on identifiers that cannot be mistaken — DOI, PMID, PMC,
arXiv — because post text is written for humans and varies by channel. The
"study the paper" link is usually hyperlinked, so its URL lives in the message
entities and never appears in the text.

```
[1/3] retrieved      Attention Is All You Need
[2/3] retrieved      Array programming with NumPy
[3/3] metadata only  Artificial intelligence agents in cancer research

3 resolved, 2 with full text, 0 unresolved.
```

Most journals are not open access. `metadata only` is the honest outcome for
those: the paper is recorded and placed in the corpus, but its text is not
retrieved and nothing here attempts to get around a paywall.

### Follow the citations

```sh
uv run python -m eurepraxis_document.graph
cargo run -p eurepraxis-cli -- citations
uv run python -m eurepraxis_document.graph --expand 25
cargo run -p eurepraxis-cli -- leads ingest
```

Both document formats already carry their reference lists and both were being
discarded. A review's bibliography is a curated reading list — an expert's
judgement about what matters, assembled at a cost no keyword search reproduces —
so parsing it turns one retrieved paper into its neighbourhood.

```
  cited by 5    10.1016/S2352-3026(23)00118-7
  cited by 5    10.1001/jama.2014.10517
  cited by 4    10.1016/S0140-6736(10)61029-X

1950 works cited but not held.
```

What the corpus cites but does not hold is the list worth ingesting next, and
`--expand` queues it as leads so those papers enter by the same path as
everything else.

The graph also makes corroboration honest. Three papers citing the same source
are not three independent witnesses however separate their authors — they are
repeating something — and that cannot be detected without it.

References carrying no identifier are kept but not matched: titles collide and
journal abbreviations vary, so a title match would invent edges. Of 2535
references parsed here, 2020 carry one.

### Build a corpus

Anything above a single claim — contradictions, findings, gaps — needs a corpus
on one question rather than one paper.

```sh
cargo run -p eurepraxis-cli -- search "sickle cell disease AND hydroxyurea" --limit 20
cargo run -p eurepraxis-cli -- ingest "sickle cell disease AND hydroxyurea" --limit 20
```

`search` previews and stores nothing. `ingest` retrieves and stores everything
found. Results are restricted to papers whose full text Europe PMC actually
holds, since a search returning records the pipeline cannot read is worse than a
smaller one it can. One paper failing does not abandon the run.

### Retrieve full text

Finds an open-access copy, hashes it, stores it in MinIO and records it.

```sh
docker compose up -d mongodb minio
cargo run -p eurepraxis-cli -- retrieve PMID:32939066              # via Europe PMC
cargo run -p eurepraxis-cli -- retrieve 10.48550/arXiv.1706.03762  # via arXiv
cargo run -p eurepraxis-cli -- retrieve 10.1038/... --url https://example.org/paper.pdf
```

Objects are keyed by content hash, so the same document retrieved twice is
stored once.

### Parse documents into passages

```sh
docker compose up -d grobid
uv run python -m eurepraxis_document.worker
```

Each passage records the section and the page it began on:

```
documents/bdfaa68d...pdf -> 195 passages
```

```
claim text : An attention function can be described as mapping a query and ...
section    : 3.2 Attention
page       : 3
paper      : Attention Is All You Need
provenance : ["doi:10.48550/arxiv.1706.03762", "arXiv:1706.03762"]
```

The worker routes by media type. PDFs go through GROBID; publisher JATS from
Europe PMC is parsed directly, since its structure is authored rather than
reconstructed. Which parser ran is recorded on every passage, because that is
why a JATS passage has no page number — JATS describes a document, not a printed
page, and a guessed page would be worse than an absent one.

GROBID is slow — roughly a minute for a long PDF — which is why parsing is a
worker rather than part of the request path. It is only needed for PDFs, so a
run over publisher XML proceeds without it.

### Extract claims

```sh
uv run python -m eurepraxis_research.worker --batch-size 10
```

Each claim must cite a passage that was in its batch, and its quote must appear
verbatim in that passage. Claims failing either check are discarded and counted:
a pipeline that silently invents provenance is worse than one that extracts
nothing.

### Find how claims relate across papers

```sh
docker compose up -d qdrant
uv run python -m eurepraxis_research.embed
uv run python -m eurepraxis_research.contradictions --threshold 0.88
cargo run -p eurepraxis-cli -- relations contradicts
```

Comparing a corpus pairwise is quadratic: 959 claims is over 459,000 pairs.
Nearest-neighbour search over claim embeddings reduces that to a few thousand
worth a model's attention, which is what the vector layer is for.

Candidates are drawn only from *other* papers — a paper agreeing with itself is
not a finding — and the judge is told most retrieved pairs will be unrelated,
because similarity is not relatedness and a judge unable to say "unrelated"
invents relationships instead.

```
CONTRADICTS   similarity 0.945   confidence 0.90
  A: ...caused by a point mutation in the beta-globin gene that forms HbS, which
     polymerizes under hypoxic conditions and causes red blood cell sickling.
     e495058b  A rare presentation of hypersplenism in an adult female...
  B: SCD is caused by a point mutation in the β-globin gene that results in
     hemoglobin S through normal hemoglobin A polymerization under hypoxia.
     6778feae  Retinal Challenges in Sickle Cell Patients...
  why: Claim A states that HbS polymerizes under hypoxia to cause sickling,
       whereas claim B asserts HbS results from normal hemoglobin A polymerization.
```

Both claims are shown in full with their papers named, because a judgement is
only worth as much as a reader's ability to check it. `eurepraxis explain` on
either id returns the verbatim sentence each came from.

### Synthesise findings

```sh
uv run python -m eurepraxis_research.synthesise
cargo run -p eurepraxis-cli -- findings
```

A claim is what one paper says; a finding is what the literature holds. Claims
linked by agreement are clustered transitively — retrieval only ever proposes
some pairs, so if A agrees with B and B with C, all three describe one finding.

```
[ESTABLISHED FINDING] Sickle cell disease is caused by a point mutation in the
beta-globin gene that produces hemoglobin S (HbS).
  holds for  sickle cell disease
  support    2 papers, no shared authors
  agreement  partial across 2 claims
  dissent    One statement additionally asserts that HbS polymerizes under
             hypoxic conditions to cause red blood cell sickling.
```

Corroboration is only worth what its independence is worth, so author overlap
between the supporting papers is computed and shown: three papers by one group
are not three witnesses. Dissent is kept separate rather than folded into the
statement, because a finding that hides what one paper disputes is a summary
rather than evidence.

### Identify what is not established

```sh
uv run python -m eurepraxis_research.limitations   # what papers say limits their own work
uv run python -m eurepraxis_research.identify      # what those limitations leave open
cargo run -p eurepraxis-cli -- gaps
```

```
[INFERENCE] The impact of medication adherence, precise dosing adjustments, and
treatment interruptions on VOCs and related outcomes remains unclear.
  would close it  Data on medication adherence, dosing adjustments, and
                  treatment interruptions correlated with VOC outcomes
  against         There were no statistically significant differences in VOCs
                  across time points or between studied variables.
  because papers state:
    - Key variables such as medication adherence, precise hydroxyurea dosing
      adjustments, and reasons for treatment interruptions were not consistently
      recorded.
```

A gap appears in no paper, which makes it the first output that could be
invented outright. Every gap must cite a limitation the papers stated about
their own work, or a disagreement already recorded between them; one citing
nothing, or citing grounds that were not supplied, is discarded however
plausible it reads. The grounds are printed underneath so a reader can judge
the inference rather than take it.

Limitations are read from the papers' own discussion sections. Authors are
candid about small samples, short follow-up and uncontrolled confounders, and
that candour is better evidence than anything inferred from outside.

### From a gap to an experiment

```sh
uv run python -m eurepraxis_research.formulate      # problems implied by gaps
uv run python -m eurepraxis_research.solutions      # solutions already in the corpus
uv run python -m eurepraxis_research.hypotheses     # falsifiable hypotheses
uv run python -m eurepraxis_research.experiments    # designs that would test them
cargo run -p eurepraxis-cli -- problems
cargo run -p eurepraxis-cli -- explain <experiment-id>
```

Each later record has to cite the one before it. A problem that cites no gap,
a solution that cites no claim, a hypothesis that cites no problem or copies
the finding, and an experiment that cites no hypothesis are discarded. Where
the corpus contains no approach to a problem, the solution stage stores
"none in this corpus" rather than inventing one. `research start` runs these
stages after gaps.

### Ask why

```sh
cargo run -p eurepraxis-cli -- claims 10.48550/arXiv.1706.03762
cargo run -p eurepraxis-cli -- explain 62c5174a
```

```
[EVIDENCE] On the WMT 2014 English-to-French translation task, the model achieved a
single-model state-of-the-art BLEU score of 41.8 after 3.5 days on eight GPUs.

BECAUSE the source states, verbatim:
  "On the WMT 2014 English-to-French translation task, our model establishes a new
   single-model state-of-the-art BLEU score of 41.8 after training for 3.5 days on
   eight GPUs"

WHICH APPEARS IN
  section    Abstract
  page       1
  passage    #5
  paper      Attention Is All You Need
  doi        10.48550/arxiv.1706.03762
  provenance doi:10.48550/arxiv.1706.03762, arXiv:1706.03762
  retrieved  https://arxiv.org/pdf/1706.03762

EXTRACTED BY
  extract_claims@0.2.0 via gemini/gemini-flash-lite-latest
  evidence type experimental
  self-reported confidence 1.00 (uncalibrated)
```

This is the question the system exists to answer. Every line of it is stored
data, not generated prose.

`explain` accepts a claim, finding, gap, problem, solution, hypothesis, or
experiment id. Starting from an experiment walks back through the hypothesis,
the problem, the gap, the limitation quote, the finding, and the claim ids.
`explain <claim-id>` continues from a claim id to the passage, as above.

```
[PROPOSAL] Measure fetal hemoglobin two years after hydroxyurea is stopped.
  expected       Levels no longer elevated.

BECAUSE this hypothesis:
  [HYPOTHESIS] The fetal-hemoglobin rise falls back within two years of stopping.
    would falsify  Levels still elevated two years after stopping.

  BECAUSE this problem:
    [INFERENCE] Does the fetal-hemoglobin rise persist past a year?
      would address  Whether the rise is still present after twelve months.

    BECAUSE this gap:
      Whether the rise persists beyond a year is unestablished.

    WHICH FOLLOWS FROM
      "Follow-up did not exceed twelve months."

    ON FINDING
      Hydroxyurea raises fetal hemoglobin.

    CLAIMS
      <claim-id>
    `explain <id>` continues to the passage.
```

### The rest of the stack

```sh
docker compose up -d                 # MongoDB, Qdrant, Redis, MinIO, GROBID
uv run uvicorn eurepraxis_api.main:app --reload    # API on :8000
uv run python -m eurepraxis_mcp.server             # MCP server
```

### Tests

```sh
cargo test --workspace               # adapters run against recorded fixtures
uv run pytest                        # evidence chain and schema
```

No test touches the network, so a provider being down cannot redden CI.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for why each piece exists.
