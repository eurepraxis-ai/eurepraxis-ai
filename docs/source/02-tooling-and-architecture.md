






















For Eurepraxis, I would treat the system as a research operating system rather than a conventional RAG application. The stack needs to handle ingestion, scientific retrieval, document processing, evidence provenance, agent orchestration, computation, APIs, and long-running jobs.
A strong high-level stack would be:
Layer	Recommended technology	Purpose
Core infrastructure	Rust	High-performance ingestion, crawling, document handling, workers
Scientific/AI layer	Python	NLP, ML, bioinformatics, scientific analysis
API	FastAPI	External/internal HTTP API
Agent protocol	FastMCP	Expose research capabilities to AI agents
CLI	Rust + clap	eurepraxis research ... terminal interface
Database	MongoDB	Research entities, evidence, provenance, jobs
Vector search	Qdrant or MongoDB Atlas Vector Search	Semantic literature retrieval
Object storage	S3/MinIO	PDFs, supplementary files, extracted artifacts
Cache	Redis	Caching, rate limits, temporary state
Job queue	Temporal	Long-running research workflows
Messaging	NATS or RabbitMQ	Service/event communication
Search	OpenSearch	Full-text/metadata search
LLM gateway	LiteLLM	Multiple model providers behind one interface
Embeddings	BGE / E5 / provider embeddings	Semantic retrieval
PDF extraction	GROBID + PyMuPDF	Scientific document parsing
Web extraction	Trafilatura + Playwright	Articles/web pages
Scientific NLP	SciSpaCy + Transformers	Entity/claim extraction
Bioinformatics	Biopython + HMMER + BLAST	Biological research workflows
Data validation	Pydantic	Typed scientific/API models
Observability	OpenTelemetry + Prometheus + Grafana	Trace research workflows
Deployment	Docker + Kubernetes	Production deployment
CI/CD	GitHub Actions	Testing/deployment
1. Rust should handle the infrastructure
Given your existing Rust/Python direction, I would not make Python responsible for everything.
Rust could contain:

eurepraxis/
├── cli/
├── ingestion/
├── crawler/
├── document/
├── scheduler/
├── workers/
├── connectors/
└── core/

Important Rust crates:
* tokio — asynchronous runtime
* reqwest — HTTP
* axum — lightweight HTTP services where needed
* clap — CLI
* serde — serialization
* serde_json — JSON
* tracing — structured logging
* sqlx — if you eventually add PostgreSQL
* mongodb — MongoDB driver
* redis — Redis
* async-trait — async abstractions
* scraper — HTML parsing
* url — URL/DOI handling
* sha2 — document/content hashing
* rayon — CPU parallelism where appropriate
Rust is particularly useful for your ingestion pipeline because you may eventually be processing thousands or millions of documents.
2. Python should be the scientific engine
This is where Eurepraxis becomes substantially different from a normal AI agent.
Core:

FastAPI
Pydantic
httpx
asyncio

Scientific/NLP:

Transformers
sentence-transformers
scikit-learn
SciPy
NumPy
pandas
SciSpaCy
NetworkX

Bioinformatics:

Biopython
PyHMMER

Potentially:

PyTorch
RDKit
Scanpy

depending on the research domains you eventually support.
For example:

Paper
   ↓
Entities
   ↓
Claims
   ↓
Evidence
   ↓
Findings
   ↓
Limitations
   ↓
Research gaps
   ↓
Problems
   ↓
Hypotheses
   ↓
Experiments

This should be represented as structured data, not just generated prose.
3. GROBID is particularly important
For scientific papers, I would strongly consider:
GROBID
It converts scientific PDFs into structured documents and identifies things such as:
* title
* authors
* affiliations
* sections
* references
* figures
* tables
* citations
Then PyMuPDF can handle lower-level PDF operations.
The pipeline becomes:

PDF
 ↓
GROBID
 ↓
TEI/XML
 ↓
Structured paper
 ↓
Section-level chunks
 ↓
Claims/evidence

This is substantially better than simply throwing the PDF into an LLM.
4. You need a proper retrieval layer
I would use multiple retrieval mechanisms rather than relying entirely on vector search.

                 ┌── BM25/full text
                 │
Research query ──┼── Vector similarity
                 │
                 ├── Metadata filtering
                 │
                 └── Citation graph

A possible stack:
OpenSearch for lexical/full-text retrieval.
Qdrant for vector retrieval.
MongoDB for authoritative structured research records.
This gives you:

"What papers discuss X?"
        ↓
keyword retrieval
        +
semantic retrieval
        +
citation relationships
        ↓
ranked evidence set

5. The citation/evidence graph is crucial
This may become the most important architectural component.
Don't model Eurepraxis as:

Paper → Summary

Model it as:

Paper
 │
 ├── Claim
 │    └── Evidence
 │
 ├── Finding
 │
 ├── Method
 │
 ├── Limitation
 │
 └── Citation
       │
       ▼
     Paper

Then:

Finding
   ↓
Limitation
   ↓
Gap
   ↓
Problem
   ↓
Existing solution
   ↓
Unresolved limitation
   ↓
Hypothesis
   ↓
Experiment

MongoDB is good for storing these heterogeneous entities.
6. Temporal workflows are extremely important
This is one area where I would seriously consider Temporal.
A research investigation could take:
* minutes
* hours
* days
* weeks
For example:

StartResearch()
      ↓
ResolvePaper()
      ↓
RetrieveFullText()
      ↓
SearchPubMed()
      ↓
SearchScienceDirect()
      ↓
SearchWeb()
      ↓
Deduplicate()
      ↓
AnalyzeEvidence()
      ↓
IdentifyGaps()
      ↓
GenerateProblems()
      ↓
GenerateHypotheses()
      ↓
Validate()
      ↓
GenerateReport()

You don't want a FastAPI request sitting open for three hours.
Temporal allows the workflow to pause, retry, resume and survive service failures.
7. FastMCP should expose high-level scientific capabilities
Don't expose 50 low-level HTTP calls to the model.
Expose meaningful research operations:

resolve_paper()
search_literature()
retrieve_paper()
analyze_paper()
extract_claims()
find_contradictions()
identify_gaps()
find_unsolved_problems()
analyze_existing_solutions()
generate_hypotheses()
design_experiment()
generate_report()

Then the agent can reason about the research process rather than manually orchestrating every API call.
8. Use an LLM gateway
I would put LiteLLM between Eurepraxis and model providers.

                  ┌── OpenAI
                  ├── Anthropic
Eurepraxis Agent ─┤
                  ├── Gemini
                  ├── local models
                  └── future models

This prevents the entire architecture from becoming dependent on one provider.
You can also route tasks differently:

Cheap model
 → classification
 → metadata extraction
 → deduplication

Strong model
 → synthesis
 → contradiction analysis
 → hypothesis generation

Scientific/local models
 → specialized biological analysis

9. Build a source connector layer
This is another major architectural boundary.

SourceConnector
      │
      ├── Telegram
      ├── PubMed
      ├── PMC
      ├── NCBI
      ├── ScienceDirect
      ├── Crossref
      ├── OpenAlex
      ├── arXiv
      ├── Semantic Scholar
      ├── News
      └── Web

Every connector should normalize into a common schema:

Source
Paper
Author
Publication
Document
Citation

This prevents your research engine from becoming tightly coupled to individual providers.
10. Provenance should be first-class
Every important AI-generated statement should be traceable.
For example:

{
  "claim": "Gene X is associated with phenotype Y",
  "source": "PMID:12345678",
  "location": {
    "section": "Results",
    "page": 7
  },
  "evidence_type": "experimental",
  "confidence": 0.94
}

Then Eurepraxis can distinguish:

[EVIDENCE]
[ESTABLISHED FINDING]
[INFERENCE]
[HYPOTHESIS]
[PROPOSAL]

This is essential if the system is eventually producing genuinely novel research ideas.
11. Observability should be designed from day one
Research agents can fail in complicated ways.
You want to know:

Research ID
    ↓
Agent decision
    ↓
Tool call
    ↓
API response
    ↓
Retrieved documents
    ↓
LLM reasoning step
    ↓
Evidence generated

Use:
* OpenTelemetry
* Prometheus
* Grafana
* structured tracing logs
* Langfuse or similar LLM observability
You should be able to answer:
Why did Eurepraxis propose this research problem?
That is much more important than ordinary application logging.
12. My recommended first version
I would not start with Kubernetes, NATS, OpenSearch, Temporal, Qdrant and 20 microservices simultaneously.
Start with:

                 EUREPRAXIS
                     │
              ┌──────┴──────┐
              │             │
           Rust           Python
              │             │
             CLI         FastAPI
              │             │
              └──────┬──────┘
                     │
                  FastMCP
                     │
             Research Agent
                     │
        ┌────────────┼────────────┐
        │            │            │
     MongoDB       Qdrant       Redis
        │            │
        └──────┬─────┘
               │
           S3 / MinIO
               │
        PDFs / Documents

Then add:
Phase 2: GROBID + OpenSearch + better citation graph Phase 3: Temporal + distributed workers Phase 4: specialized scientific/bioinformatics agents Phase 5: autonomous hypothesis/experiment planning
The most important technologies aren't actually the LLM or MCP. The core differentiator of Eurepraxis should be its evidence/provenance model + research knowledge graph + autonomous scientific workflow. That is what can turn it from “another research chatbot” into an actual research-discovery system.

Who would fund this kind of a project
Yes. Eurepraxis is actually a plausible candidate for research/innovation funding because it sits at the intersection of AI, scientific infrastructure, computational biology, and research acceleration.
I would divide potential funders into four levels.
1. Zambia: easiest place to establish the project
National Science and Technology Council (NSTC) would be one of the first organizations I'd approach. Its National Research Fund supports basic/applied research, innovation, national challenges, commercialization, and research capacity.
National Technology Business Centre (NTBC) is particularly relevant if you position Eurepraxis as a technology product rather than purely academic research. Its Technology Business Development Fund supports early-stage startups and commercialization of innovative technology.
The National Innovation Initiative (NII) is another route. It supports prototype improvement, pilot implementation, incubation, partnerships and IP protection, and allows Zambian individuals or groups to apply.
There is also the Zambia Research and Development Centre (ZRDC), which explicitly lists R&D, ICT solutions, education, environmental sustainability and data-driven decision-making among its funding areas and accepts applications from startups and individuals as well as institutions.
2. African research funding
This is where Eurepraxis becomes much more interesting.
The Science Granting Councils Initiative (SGCI) currently has a multilateral call covering AI and digital technologies, health, agriculture, energy and environment. Zambia is explicitly one of the participating countries, with funding ranging from CAD 50,000–300,000 per consortium member.
That could be a very good route if you build a consortium involving, for example:
CBU + another African university/research institute + Eurepraxis engineering team.
The proposal could be:
Eurepraxis: An AI-powered scientific discovery infrastructure for accelerating African research.
That's much stronger than pitching it as “an AI chatbot that searches papers.”
3. Major international scientific funders
The really interesting one is ARPA-H.
ARPA-H currently has a program called IGoR — Intelligent Generator of Research whose stated objective is remarkably close to what you're describing: using AI to identify knowledge gaps, generate hypotheses, design experiments and accelerate biological research. It specifically calls for AI orchestration, computational biology, mechanistic modelling, experimental design and distributed research infrastructure.
This is almost a direct validation of the broader concept behind Eurepraxis.
ARPA-H also explicitly funds AI, robotics and computational biology for healthcare and looks for high-risk, high-impact technologies rather than incremental improvements.
Other potential international funders include:
* NIH — particularly if Eurepraxis becomes biomedical/bioinformatics focused.
* Wellcome — if focused on health and biological research.
* Bill & Melinda Gates Foundation — particularly global health, agriculture and development applications. Its funding model includes strategic investments in for-profit companies, although it generally does not accept unsolicited proposals.
* Chan Zuckerberg Initiative — biomedical/scientific infrastructure and open science.
* Horizon Europe / European Commission — large collaborative research projects.
* IDRC — especially African research, digital technologies and development.
* African Union / Africa CDC-related programs — if positioned around African health research infrastructure.
4. Venture capital
VC becomes appropriate if Eurepraxis develops into a commercial research platform.
Potential positioning:
“The AI infrastructure layer for scientific discovery.”
Rather than:
“An AI that summarizes scientific papers.”
The first is potentially a major technology company. The second is a crowded feature.
Potential investor categories would include:
* AI infrastructure VCs
* Deep-tech investors
* Computational biology investors
* Scientific software investors
* Future-of-research investors
* African technology VCs
But I would not start with VC.
I'd first build a working prototype and obtain research validation.
The funding strategy I would use
For you specifically, I'd structure it approximately like this:
Stage 1 — Prototype
Self-funded / university resources.
Build:

Telegram
   ↓
Paper resolver
   ↓
PubMed / PMC / Crossref / OpenAlex
   ↓
GROBID
   ↓
Evidence extraction
   ↓
Research-gap detection
   ↓
Terminal report

Cost: relatively low.
Stage 2 — Research validation
Apply through CBU/NSTC/NTBC/ZRDC and collaborate with actual researchers.
The CBU route is worth noting: CBU's 2026 research seed grant offered up to K150,000 per project, although that particular call was restricted to CBU staff rather than students.
So you could potentially have a faculty researcher act as PI while you contribute the engineering.
Stage 3 — African grant
Build a consortium and target something like the SGCI call.
Stage 4 — International
Once you can demonstrate:
Eurepraxis found X previously overlooked relationships/gaps → researchers validated them → Y hypotheses were generated → Z experiments/research projects resulted.
Then approach organizations such as ARPA-H, Wellcome, CZI, Gates, NIH, etc.
The most important point
I wouldn't pitch Eurepraxis as:
“I built an autonomous AI research agent.”
I'd pitch it as:
“We are building infrastructure that reduces the time between scientific knowledge and new scientific discovery by automatically connecting evidence, contradictions, knowledge gaps, unresolved problems, hypotheses and experimentally testable research directions.”
That is a much more fundable research proposition.
And ARPA-H's IGoR program is particularly notable because its stated architecture—AI orchestration that identifies knowledge gaps and designs experiments—is very close to the direction you're taking Eurepraxis.
The opportunity is therefore not merely to build another AI research assistant. You could frame Eurepraxis as African-built scientific discovery infrastructure, initially focused on areas such as bioinformatics, health, agriculture and environmental science.
￼
￼
￼
Sources

How much do these organizations fund?
The amounts vary enormously depending on the specific program. For Eurepraxis, I would think about them in tiers:
Funder/program	Typical/relevant funding scale	Fit for Eurepraxis
NSTC National Research Fund	Varies by call	High
NSTC Science, Technology & Innovation Youth Fund	Up to K1,000,000/project	Very high
NTBC Technology Business Development Fund	Call-dependent	High
SGCI / African collaborative research	CAD 50,000–300,000 per consortium member in the referenced call	Very high
IDRC AI4D Africa	Some AI calls have offered up to CAD 1 million/project	Very high
Wellcome	Often hundreds of thousands of pounds, depending on scheme	High if health/biomedical
NIH R01	2025 average ≈ US$664,005/year	High for biomedical research
CZI	Highly variable; individual programs can range from smaller grants to multi-million-dollar collaborative programs	High for open science
ARPA-H	Millions to tens/hundreds of millions at program level	Very high conceptually, but difficult
Zambia: potentially the most realistic starting point
The NSTC Science, Technology and Innovation Youth Fund is particularly interesting for you. Its current information lists a maximum of K1 million per project, with a typical duration of 6–12 months. ICT and AI are explicitly among its priority areas.
That means a first Eurepraxis grant could theoretically be:
K1,000,000 ≈ US$35–50k, depending on the exchange rate.
That is enough to build a serious first research prototype rather than just a student project.
The broader National Research Fund does not specify one universal amount; its maximum varies according to the particular call. It explicitly includes AI, health, agriculture and environmental sustainability among its areas.
Africa: much larger
The SGCI opportunity I mentioned is substantially larger. The referenced collaborative call provides CAD 50,000–300,000 per consortium member.
So, for example, a three-member consortium could potentially represent:
CAD 150,000–900,000
depending on the approved amounts and consortium structure.
However, this isn't simply a grant that an individual developer can request; eligibility and consortium requirements matter.
IDRC has also run AI4D Africa calls at an even larger scale. Its 2025 call on the socioeconomic impacts of AI in Africa offered up to CAD 1 million per project, with projects lasting up to 36 months.
NIH
NIH is enormous, but you wouldn't normally approach it saying:
"Fund my AI startup."
You would generally propose a research program through an appropriate funding mechanism and usually work through an eligible institution.
For perspective, NIH reports that the average R01-equivalent award in FY2025 was about US$664,005.
The R01 itself doesn't have a universal fixed ceiling; budgets are generally based on the actual needs of the proposed research and the particular funding opportunity.
Wellcome
Wellcome can fund very substantial research programs. For example, its Career Development Award says annual expenditure is usually below £250,000 excluding the applicant's salary, normally over up to eight years.
However, this particular scheme is for established researchers, so it isn't an obvious first funding route for you personally.
Wellcome has also funded infrastructure and evidence-synthesis initiatives, which makes the broader Eurepraxis concept potentially relevant if you focus it on biomedical research.
CZI
CZI operates at several scales. It has awarded approximately $7.22 billion in grants since 2015 and nearly $300 million in venture investments.
For example, CZI previously awarded $68 million to 38 collaborative Human Cell Atlas teams.
Its Open Science program specifically funds tools, platforms and organizations intended to make scientific knowledge more open and reproducible.
That aspect is quite relevant to Eurepraxis.
ARPA-H is a completely different scale
This is the extreme end.
The reason I highlighted ARPA-H isn't because I think you should immediately apply for a $100M project. It's because their IGoR program is almost uncannily aligned with the direction of Eurepraxis.
IGoR explicitly seeks an AI-enabled system that:
* identifies knowledge gaps,
* generates hypotheses,
* designs experiments,
* connects researchers,
* standardizes experimental protocols,
* and feeds experimental results back into models.
It is planned as a 5-year program.
ARPA-H programs can reach extraordinary funding levels. For comparison, its current GIVE program has up to $125 million available across the program, while individual recent awards include $33.9M and $9.9M awards.
But there is a major qualification: ARPA-H is U.S.-focused, and IGoR has specific eligibility, teaming and contracting requirements. You would likely need to participate through an appropriate U.S./international partnership rather than simply applying as a Zambian individual.
What I would target for Eurepraxis
I'd actually set three funding targets:
Prototype: K500k–K1m
Enough for servers, APIs, models, researchers, engineering and a 6–12 month prototype.
Research platform: US$100k–500k
Enough to establish Eurepraxis as a real research infrastructure project involving CBU/research institutes and multiple scientific domains.
Major scientific infrastructure: US$1M–10M+
At this level, Eurepraxis becomes something much bigger:
An autonomous scientific discovery infrastructure for African research.
That could include dedicated compute, large-scale literature ingestion, scientific knowledge graphs, domain-specific agents, laboratory partnerships and experimental validation.
The important point is that you don't need millions to start. A K1 million-class Zambian grant could be enough to demonstrate the core system, and a successful demonstration gives you something far more valuable when approaching CAD-million or USD-million international funders: evidence that Eurepraxis actually works.
￼
￼
￼
Sources


Today 10:22 PM
based on the tech stack, which project manager should I use?

Turbopack, Bazel or any better recommendation?

Also which design pattern should I focus on?
DDD, or anything better


For Eurepraxis, I would not use Turbopack or Bazel as the primary project/build manager. Those solve different problems.

Given your proposed stack:

Rust
Python
FastAPI
FastMCP
MongoDB
Redis
scientific/ML libraries
CLI
potentially multiple workers/services

I would build it as a polyglot monorepo with Bazel only if/when the repository becomes large enough to justify it. For the initial architecture, there is a better balance.

My recommendation
Project structure

Use:

Bun workspaces / Turborepo only if you have a substantial TypeScript layer.

For Eurepraxis specifically, I'd instead use:

eurepraxis/
│
├── apps/
│   ├── api/                  # FastAPI
│   ├── mcp/                  # FastMCP
│   └── cli/                  # Rust CLI
│
├── services/
│   ├── ingestion/            # Rust
│   ├── crawler/              # Rust
│   ├── document-worker/      # Python
│   ├── research-worker/      # Python
│   └── report-worker/        # Python
│
├── packages/
│   ├── schemas/              # Shared schemas
│   ├── prompts/
│   └── research-model/
│
├── infrastructure/
│   ├── docker/
│   ├── mongodb/
│   ├── redis/
│   └── observability/
│
├── research/
│   ├── pipelines/
│   ├── experiments/
│   └── evaluations/
│
├── docs/
│
├── Cargo.toml
├── pyproject.toml
├── uv.lock
├── Dockerfile
└── compose.yaml
Rust

Use Cargo.

Don't introduce another Rust build system unless you have a specific reason.

Cargo workspace
    │
    ├── eurepraxis-cli
    ├── eurepraxis-ingestion
    ├── eurepraxis-crawler
    ├── eurepraxis-core
    └── eurepraxis-common
Python

Use uv + pyproject.toml.

I'd strongly recommend uv rather than trying to make Poetry/Pipenv/etc. the center of this project.

Python workspace
    │
    ├── api
    ├── mcp
    ├── research
    ├── document
    └── evaluation

This gives you extremely fast Python dependency/environment management.

What about Turbopack?

Don't use Turbopack for Eurepraxis's backend.

Turbopack is a JavaScript/TypeScript bundler, primarily relevant to Next.js development.

Your core system isn't a Next.js application.

If you eventually create:

eurepraxis.ai

with a Next.js frontend, then Turbopack makes sense inside the frontend.

So:

Eurepraxis
│
├── Backend
│   ├── Rust
│   └── Python
│
└── Web
    └── Next.js + Turbopack
What about Bazel?

Bazel becomes interesting later.

If Eurepraxis eventually looks like:

50+ services
multiple languages
Rust
Python
TypeScript
C++
CUDA
ML models
large test suite
distributed builds
multiple deployment targets

then Bazel becomes compelling.

But initially it would introduce substantial build-system complexity without solving your most important problems.

I would not start with Bazel.

Start with:

Cargo
+
uv
+
Docker
+
GitHub Actions

and introduce Bazel when repository scale actually demands it.

The more important question: architecture

This is where I'd make a stronger recommendation.

I wouldn't choose DDD alone.

I'd use:

Domain-Driven Design + Hexagonal Architecture + Event-Driven Architecture + CQRS selectively

This combination fits Eurepraxis extremely well.

1. DDD

DDD should define your research domain, not your technical services.

Your core domain might contain:

ResearchProject
Paper
Publication
Author
Document
Claim
Evidence
Finding
ResearchGap
Problem
Hypothesis
Experiment
Source
Citation
Report

For example:

ResearchProject
      │
      ├── Papers
      │
      ├── Evidence
      │
      ├── Findings
      │
      ├── Gaps
      │
      ├── Problems
      │
      ├── Hypotheses
      │
      └── Experiments

This is where DDD is extremely useful.

2. Hexagonal Architecture

I'd make the research domain independent from external APIs and AI providers.

Instead of:

ResearchService
    ↓
PubMed API
    ↓
OpenAI
    ↓
MongoDB

do:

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

Your domain shouldn't know that PubMed exists.

It should know:

class LiteratureRepository(Protocol):
    async def search(self, query: SearchQuery) -> list[Paper]:
        ...

Then:

PubMedAdapter
ScienceDirectAdapter
OpenAlexAdapter

implement that interface.

This becomes extremely valuable when APIs change.

3. Ports and adapters

Your system will have a huge number of external dependencies.

For example:

LLM
PubMed
NCBI
ScienceDirect
Crossref
OpenAlex
News APIs
Web crawler
MongoDB
S3
Redis
Telegram

Don't let these leak into the domain.

Use:

ports/
    LiteratureProvider
    DocumentStore
    EmbeddingProvider
    LLMProvider
    SearchProvider
    ObjectStorage
    ReportRepository

and:

adapters/
    PubMedAdapter
    ElsevierAdapter
    OpenAlexAdapter
    OpenAIAdapter
    AnthropicAdapter
    MongoRepository
    S3Storage

This is probably more important to Eurepraxis than DDD itself.

4. Event-driven architecture

This is where Eurepraxis becomes interesting.

A research investigation isn't one function.

It's a workflow.

For example:

PaperReceived
      ↓
PaperResolved
      ↓
DocumentRetrieved
      ↓
DocumentParsed
      ↓
EvidenceExtracted
      ↓
RelatedLiteratureFound
      ↓
ResearchGapsIdentified
      ↓
ProblemsExtracted
      ↓
HypothesesGenerated
      ↓
ReportGenerated

These should become domain events.

For example:

{
  "event": "ResearchGapIdentified",
  "research_id": "...",
  "gap_id": "...",
  "timestamp": "...",
  "source_ids": []
}

Then different workers can react.

ResearchGapIdentified
       │
       ├── Problem Analyzer
       ├── Literature Expansion
       ├── Evidence Validator
       └── Hypothesis Generator

This is much better than one enormous ResearchService.

5. CQRS — but selectively

I wouldn't implement full CQRS everywhere.

Use it where the read/write patterns are genuinely different.

For example:

Write model
Paper
Claim
Evidence
Gap
Problem
Hypothesis
Experiment
Read models
ResearchDashboard
EvidenceTimeline
PaperGraph
ProblemGraph
ResearchReport

Your final report doesn't need to reconstruct 500 MongoDB documents every time.

Generate a ResearchReport projection.

Domain events
      ↓
Projection workers
      ↓
ResearchReport
      ↓
CLI
6. Don't make every component an AI agent

This is another architectural decision I'd make early.

Avoid:

Agent 1
Agent 2
Agent 3
Agent 4
Agent 5
Agent 6

just because "multi-agent" sounds sophisticated.

Instead:

Research Orchestrator
        │
        ├── Retrieval
        ├── Document Analysis
        ├── Evidence Analysis
        ├── Gap Detection
        ├── Problem Analysis
        ├── Hypothesis Generation
        └── Report Generation

Only use autonomous agents where autonomous decision-making actually adds value.

The majority of the system should be deterministic pipelines.

7. The key abstraction: Evidence

If I were designing Eurepraxis from scratch, I'd make Evidence one of the central domain objects.

Not:

Paper → Summary

but:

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

For example:

Paper A
  │
  └── Passage #182
        │
        └── Claim C17
              │
              └── Evidence E32
                    │
                    └── supports Finding F8

Then a report can answer:

"Why did Eurepraxis identify this as a research gap?"

by traversing the evidence chain.

That's a major differentiator.

8. Suggested final architecture

I'd aim for this:

                         ┌─────────────┐
                         │  Eurepraxis │
                         │     CLI     │
                         └──────┬──────┘
                                │
                         ┌──────▼──────┐
                         │   FastAPI   │
                         └──────┬──────┘
                                │
                         ┌──────▼──────┐
                         │   FastMCP   │
                         └──────┬──────┘
                                │
                    ┌───────────▼───────────┐
                    │ Research Orchestrator │
                    └───────────┬───────────┘
                                │
            ┌───────────────────┼───────────────────┐
            │                   │                   │
            ▼                   ▼                   ▼
       Retrieval            Analysis           Synthesis
            │                   │                   │
       ┌────┴────┐        ┌─────┴─────┐       ┌────┴────┐
       │         │        │           │       │         │
     NCBI    OpenAlex   Evidence    Gaps   Problems  Reports
       │         │        │           │       │         │
       └─────────┴────────┴───────────┴───────┴─────────┘
                                │
                         Domain Events
                                │
                         ┌──────▼──────┐
                         │   MongoDB   │
                         └─────────────┘
                                │
                    ┌───────────┴──────────┐
                    ▼                      ▼
                 Qdrant                 S3/MinIO
               embeddings                  PDFs

And underneath:

DDD
+
Hexagonal Architecture
+
Event-Driven Workflows
+
Selective CQRS
My concrete technology choices

If I were starting the repository tomorrow:

Language
├── Rust
└── Python

Rust
├── Tokio
├── Axum
├── Reqwest
├── Serde
├── Clap
└── Tracing

Python
├── FastAPI
├── FastMCP
├── Pydantic
├── httpx
├── uv
├── PyMuPDF
├── GROBID
├── Transformers
├── sentence-transformers
└── Biopython

Infrastructure
├── MongoDB
├── Qdrant
├── Redis
├── S3/MinIO
└── Docker Compose

Workflow
└── Temporal

Observability
├── OpenTelemetry
├── Prometheus
└── Grafana

Architecture
├── DDD
├── Hexagonal
├── Event-driven
└── Selective CQRS

One correction to my earlier recommendation: I would now put Temporal higher on the priority list. Eurepraxis has inherently long-running, failure-prone workflows—retrieving dozens of papers, parsing them, calling multiple APIs, retrying rate limits, running LLM analysis, and generating reports. A durable workflow engine is much more valuable here than prematurely adopting Bazel.

And I would make Rust + Python a deliberate boundary, not just "two languages": Rust owns infrastructure-intensive work; Python owns scientific/AI computation. That gives Eurepraxis a clean technical identity rather than creating a polyglot monorepo for its own sake.