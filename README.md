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
