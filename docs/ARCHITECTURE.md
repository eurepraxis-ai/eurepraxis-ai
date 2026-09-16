# Architecture

## Principle

Eurepraxis is a **research operating system**. It must handle ingestion, scientific retrieval, document
processing, evidence provenance, agent orchestration, computation, APIs and long-running jobs — a wider
surface than a conventional RAG application.

The core differentiator is the **evidence/provenance model + research knowledge graph + autonomous
scientific workflow**. The LLM and MCP layers are replaceable commodities; those three are not.

---

## 1. The language boundary

Rust and Python are a **deliberate boundary**, not incidental polyglot. Each owns a category of work:

| | Owns | Why |
|---|---|---|
| **Rust** | Ingestion, crawling, document handling, scheduling, workers, connectors, CLI | Throughput. The pipeline may eventually process millions of documents. |
| **Python** | NLP, ML, bioinformatics, scientific analysis, API, agent protocol | The scientific ecosystem lives here and has no Rust equivalent. |

Python is *not* responsible for everything. That boundary gives the system a clean technical identity.

**Rust crates:** tokio, reqwest, axum, clap, serde, serde_json, tracing, mongodb, redis, async-trait,
scraper, url, sha2, rayon. (sqlx only if PostgreSQL is added later.)

**Python:** FastAPI, FastMCP, Pydantic, httpx, asyncio · Transformers, sentence-transformers,
scikit-learn, SciPy, NumPy, pandas, SciSpaCy, NetworkX · Biopython, PyHMMER · optionally PyTorch, RDKit,
Scanpy depending on the research domains supported.

---

## 2. Stack

| Layer | Technology | Purpose |
|---|---|---|
| Core infrastructure | Rust | Ingestion, crawling, document handling, workers |
| Scientific/AI layer | Python | NLP, ML, bioinformatics, scientific analysis |
| API | FastAPI | External/internal HTTP API |
| Agent protocol | FastMCP | Expose research capabilities to AI agents |
| CLI | Rust + clap | `eurepraxis research ...` terminal interface |
| Database | MongoDB | Research entities, evidence, provenance, jobs |
| Vector search | Qdrant (or MongoDB Atlas Vector Search) | Semantic literature retrieval |
| Object storage | S3/MinIO | PDFs, supplementary files, extracted artifacts |
| Cache | Redis | Caching, rate limits, temporary state |
| Workflow engine | Temporal | Long-running research workflows |
| Messaging | NATS or RabbitMQ | Service/event communication |
| Search | OpenSearch | Full-text/metadata search |
| Model providers | Anthropic / OpenAI / Gemini / DeepSeek / Nova / Bedrock | Multiple vendors behind one port |
| Embeddings | BGE / E5 / provider embeddings | Semantic retrieval |
| PDF extraction | GROBID + PyMuPDF | Scientific document parsing |
| Web extraction | Trafilatura + Playwright | Articles/web pages |
| Scientific NLP | SciSpaCy + Transformers | Entity/claim extraction |
| Bioinformatics | Biopython + HMMER + BLAST | Biological research workflows |
| Data validation | Pydantic | Typed scientific/API models |
| Observability | OpenTelemetry + Prometheus + Grafana | Trace research workflows |
| Deployment | Docker + Kubernetes | Production deployment |
| CI/CD | GitHub Actions | Testing/deployment |

---

## 3. Architectural patterns

DDD alone is insufficient. The combination is:

**DDD + Hexagonal Architecture + Event-Driven Architecture + selective CQRS**

### 3.1 DDD — defines the *research domain*, not the technical services

The ubiquitous language is scientific: `ResearchProject`, `Paper`, `Publication`, `Author`, `Document`,
`Claim`, `Evidence`, `Finding`, `ResearchGap`, `Problem`, `Hypothesis`, `Experiment`, `Source`, `Citation`,
`Report`. See [DOMAIN-MODEL.md](DOMAIN-MODEL.md).

### 3.2 Hexagonal — ports and adapters

> **This matters more to Eurepraxis than DDD itself.**

The system has an unusually large external-dependency surface — PubMed, NCBI, PMC, ScienceDirect, Crossref,
OpenAlex, arXiv, Semantic Scholar, news APIs, a web crawler, MongoDB, S3, Redis, Telegram, and multiple LLM
providers. All of them change without warning. **The domain must not know PubMed exists.**

```
                 ┌── PubMed
                 ├── ScienceDirect
                 ├── OpenAlex
                 ├── Web
                 ├── LLM
                 └── MongoDB
                       ▲
                       │
                 Adapter layer
                       ▲
                       │
                 Domain/Application
                       │
                 Eurepraxis Core
```

The domain knows only protocols:

```python
class LiteratureRepository(Protocol):
    async def search(self, query: SearchQuery) -> list[Paper]: ...
```

| Ports | Adapters |
|---|---|
| `LiteratureProvider`, `DocumentStore`, `EmbeddingProvider`, `LLMProvider`, `SearchProvider`, `ObjectStorage`, `ReportRepository` | `PubMedAdapter`, `ElsevierAdapter`, `OpenAlexAdapter`, `OpenAIAdapter`, `AnthropicAdapter`, `MongoRepository`, `S3Storage` |

Every connector normalizes into one common schema — `Source`, `Paper`, `Author`, `Publication`, `Document`,
`Citation` — so no provider gets to shape the core.

### 3.3 Event-driven — a research investigation is a workflow, not a function

Domain events let independent workers react to progress instead of one enormous `ResearchService`:

```
ResearchGapIdentified
       │
       ├── Problem Analyzer
       ├── Literature Expansion
       ├── Evidence Validator
       └── Hypothesis Generator
```

### 3.4 CQRS — selectively

Only where read and write patterns genuinely diverge.

- **Write model:** Paper, Claim, Evidence, Gap, Problem, Hypothesis, Experiment
- **Read models (projections):** ResearchDashboard, EvidenceTimeline, PaperGraph, ProblemGraph, ResearchReport

A final report should not reconstruct 500 MongoDB documents on every request. Project it:

```
Domain events → Projection workers → ResearchReport → CLI
```

---

## 4. Retrieval is hybrid, never vector-only

```
                 ┌── BM25/full text        (OpenSearch)
                 │
Research query ──┼── Vector similarity     (Qdrant)
                 │
                 ├── Metadata filtering    (MongoDB)
                 │
                 └── Citation graph        (MongoDB)
                              ↓
                       ranked evidence set
```

MongoDB holds the authoritative structured research records.

---

## 5. Document processing: GROBID before the LLM

```
PDF → GROBID → TEI/XML → Structured paper → Section-level chunks → Claims/evidence
```

GROBID identifies title, authors, affiliations, sections, references, figures, tables and citations.
PyMuPDF handles lower-level PDF operations. This is substantially better than throwing a PDF at an LLM,
because it is what makes section- and page-level provenance possible at all.

---

## 6. Model providers

A single `LLMProvider` port sits between Eurepraxis and every vendor, so the architecture never becomes
dependent on one. Each vendor is an adapter over its official SDK — Anthropic, OpenAI, Google GenAI,
DeepSeek and Amazon's Nova API (both OpenAI-protocol-compatible, so they reuse that adapter with a
different base URL) and Amazon Bedrock via Converse.

Amazon is reached two ways, kept as separate providers because they need different credentials and
different model ids: `nova` is the bearer-token Nova API (`nova-2-lite-v1`), `bedrock` is the AWS-native
route authenticating through the ambient credential chain (`us.amazon.nova-2-lite-v1:0` — the region
inference-profile prefix is required). Conflating them would mean neither worked.

> **Revised from the original plan.** This was specified as LiteLLM. Native SDKs cost four dependencies
> instead of one, and each vendor's quirks have to be normalized in its adapter rather than by a proxy —
> but they remove a layer between the system and the model, and give direct access to vendor-specific
> features as they ship. The port is what makes the choice reversible: swapping back to a LiteLLM-backed
> adapter would change one package and nothing above it.

Selection is entirely environmental, so switching vendor is one line in `.env`:

```sh
DEFAULT_LLM_PROVIDER=gemini      # anthropic | openai | gemini | deepseek | nova
DEFAULT_GEMINI_MODEL=gemini-2.0-flash
```

Tiers may be routed to different vendors (`LLM_PROVIDER_CHEAP`, `LLM_PROVIDER_STRONG`). SDKs are imported
only when their provider is selected, so an unused vendor costs nothing.

Every completion returns the provider and model that produced it, which is recorded in
`Provenance.extracted_by` — a statement must carry which model made it, so it can be re-examined when that
model is superseded.

Current models reason before answering, and reasoning tokens are billed against the same budget as the
answer. Too small a budget therefore returns an *empty string rather than an error*, which downstream reads
as a confident "no claims in this passage". Every adapter treats empty output as a failure for that reason,
and completions report reasoning tokens so cost accounting is not silently understated.

Route by task:

| Tier | Tasks |
|---|---|
| Cheap model | Classification, metadata extraction, deduplication |
| Strong model | Synthesis, contradiction analysis, hypothesis generation |
| Scientific/local models | Specialized biological analysis |

---

## 7. MCP exposes research operations, not HTTP calls

Do not expose 50 low-level endpoints to the model. Expose meaningful scientific capabilities, so the agent
reasons about the *research process* rather than orchestrating plumbing:

```
resolve_paper()        search_literature()        retrieve_paper()
analyze_paper()        extract_claims()           find_contradictions()
identify_gaps()        find_unsolved_problems()   analyze_existing_solutions()
generate_hypotheses()  design_experiment()        generate_report()
```

---

## 8. Do not make every component an agent

Avoid multi-agent architecture adopted because it sounds sophisticated. One orchestrator over mostly
**deterministic pipelines**:

```
Research Orchestrator
        ├── Retrieval
        ├── Document Analysis
        ├── Evidence Analysis
        ├── Gap Detection
        ├── Problem Analysis
        ├── Hypothesis Generation
        └── Report Generation
```

Use autonomous agents only where autonomous decision-making genuinely adds value.

---

## 9. Observability from day one

Research agents fail in complicated ways. The trace must cover:

```
Research ID → Agent decision → Tool call → API response
           → Retrieved documents → LLM reasoning step → Evidence generated
```

OpenTelemetry + Prometheus + Grafana + structured tracing logs + Langfuse (or equivalent LLM observability).

---

## 10. Build tooling

**Cargo + uv + Docker + GitHub Actions.** Deliberately boring.

| Considered | Verdict |
|---|---|
| **Turbopack** | Wrong category — a JS/TS bundler for Next.js. Relevant only *inside* a future `eurepraxis.ai` frontend, never for the backend. |
| **Bazel** | Deferred, not rejected. Compelling at 50+ services across Rust/Python/TS/C++/CUDA with distributed builds and multiple deployment targets. Adopting it now buys build-system complexity without solving a current problem. |
| **Poetry / Pipenv** | Superseded by `uv` for speed of dependency and environment management. |
| **Turborepo / Bun workspaces** | Only if a substantial TypeScript layer appears. |

Cargo workspace: `eurepraxis-cli`, `eurepraxis-ingestion`, `eurepraxis-crawler`, `eurepraxis-core`,
`eurepraxis-common`. Python workspace via `uv` + `pyproject.toml`: api, mcp, research, document, evaluation.

---

## 11. Target architecture

```
                         ┌─────────────┐
                         │  Eurepraxis │
                         │     CLI     │
                         └──────┬──────┘
                         ┌──────▼──────┐
                         │   FastAPI   │
                         └──────┬──────┘
                         ┌──────▼──────┐
                         │   FastMCP   │
                         └──────┬──────┘
                    ┌───────────▼───────────┐
                    │ Research Orchestrator │
                    └───────────┬───────────┘
            ┌───────────────────┼───────────────────┐
            ▼                   ▼                   ▼
       Retrieval            Analysis           Synthesis
            │                   │                   │
       ┌────┴────┐        ┌─────┴─────┐       ┌────┴────┐
     NCBI    OpenAlex   Evidence    Gaps   Problems  Reports
       └─────────┴────────┴───────────┴───────┴─────────┘
                                │
                         Domain Events
                         ┌──────▼──────┐
                         │   MongoDB   │
                         └─────────────┘
                    ┌───────────┴──────────┐
                    ▼                      ▼
                 Qdrant                 S3/MinIO
               embeddings                  PDFs
```
