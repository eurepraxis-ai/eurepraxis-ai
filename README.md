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
docker compose up -d                 # MongoDB, Qdrant, Redis, MinIO
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for why each of those exists.
