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
