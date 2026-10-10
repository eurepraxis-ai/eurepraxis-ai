//! `eurepraxis` — the terminal interface to the research operating system.

use std::time::Duration;

use clap::{Parser, Subcommand};
use eurepraxis_core::model::Paper;
use eurepraxis_ingestion::adapters::EuropePmcAdapter;
use eurepraxis_ingestion::store::{
    CitationRecord, CitedWork, DocumentRecord, ExperimentChain, Explained, Explanation,
    FindingChain, FindingRecord, GapChain, GroundedExperiment, GroundedGap, GroundedHypothesis,
    GroundedProblem, GroundedSolution, HypothesisChain, LeadRecord, ProblemChain, ResolvedRelation,
    RunRecord, SolutionChain,
};
use eurepraxis_ingestion::{FullTextRetriever, MongoRepository, Reference, Resolver, S3Storage};

#[derive(Parser)]
#[command(
    name = "eurepraxis",
    version,
    about = "Research operating system: evidence, gaps, hypotheses, experiments"
)]
struct Cli {
    /// Emit machine-readable JSON instead of a rendered report.
    #[arg(long, global = true)]
    json: bool,

    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Run a research investigation.
    Research {
        #[command(subcommand)]
        action: ResearchAction,
    },
    /// Resolve a reference (DOI, PMID, title, URL) to a normalized paper.
    Resolve {
        /// A DOI, PMID, PubMed/doi.org URL, or a title to search for.
        reference: String,

        /// Persist the resolved record to MongoDB.
        #[arg(long)]
        store: bool,

        /// MongoDB connection string.
        #[arg(long, env = "MONGODB_URI", default_value = "mongodb://localhost:27017")]
        mongodb_uri: String,

        /// MongoDB database name.
        #[arg(long, env = "MONGODB_DATABASE", default_value = "eurepraxis")]
        database: String,
    },
    /// Retrieve open-access full text for a reference and store it.
    Retrieve {
        /// A DOI, PMID, PubMed/doi.org URL, or a title to search for.
        reference: String,

        /// Fetch this URL instead of searching for an open-access copy.
        #[arg(long)]
        url: Option<String>,

        #[command(flatten)]
        infra: Infra,
    },
    /// Explain why a conclusion is held, by traversing the evidence chain.
    Explain {
        /// Id of a claim, or an unambiguous prefix of one.
        id: String,

        #[command(flatten)]
        infra: Infra,
    },
    /// Search open-access literature, without storing anything.
    Search {
        /// A Europe PMC query, e.g. "sickle cell disease AND hydroxyurea".
        query: String,

        #[arg(long, default_value = "20")]
        limit: usize,
    },
    /// Build a corpus: search, retrieve full text, and store everything found.
    Ingest {
        /// A Europe PMC query.
        query: String,

        #[arg(long, default_value = "20")]
        limit: usize,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show the citation graph: what a paper cites, or what the corpus lacks.
    Citations {
        /// A paper's DOI. Omit to see what the corpus cites but does not hold.
        paper: Option<String>,

        #[arg(long, default_value = "20")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// Work with references harvested from sources such as Telegram.
    Leads {
        #[command(subcommand)]
        action: LeadAction,
    },
    /// Show experiment designs proposed for hypotheses.
    Experiments {
        #[arg(long, default_value = "10")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show falsifiable hypotheses proposed for research problems.
    Hypotheses {
        #[arg(long, default_value = "10")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show solutions the corpus already records for a problem.
    Solutions {
        #[arg(long, default_value = "10")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show the research problems implied by identified gaps.
    Problems {
        #[arg(long, default_value = "10")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show what the literature has not established.
    Gaps {
        #[arg(long, default_value = "10")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show what several independent papers jointly establish.
    Findings {
        #[arg(long, default_value = "10")]
        limit: i64,

        /// Only findings whose corroborating papers share no authors.
        #[arg(long)]
        independent: bool,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show how claims from different papers relate to one another.
    Relations {
        /// contradicts, supports, qualifies, or any.
        #[arg(default_value = "contradicts")]
        stance: String,

        #[arg(long, default_value = "10")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// List the claims extracted from a paper.
    Claims {
        /// A DOI, or the paper's record id.
        paper: String,

        #[arg(long, default_value = "20")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
}

#[derive(Subcommand)]
enum LeadAction {
    /// List references waiting to be resolved.
    List {
        #[arg(long, default_value = "20")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
    /// Resolve and retrieve everything harvested.
    Ingest {
        #[arg(long, default_value = "25")]
        limit: i64,

        #[command(flatten)]
        infra: Infra,
    },
}

#[derive(clap::Args)]
struct Infra {
    /// MongoDB connection string.
    #[arg(long, env = "MONGODB_URI", default_value = "mongodb://localhost:27017")]
    mongodb_uri: String,

    /// MongoDB database name.
    #[arg(long, env = "MONGODB_DATABASE", default_value = "eurepraxis")]
    database: String,

    /// S3-compatible endpoint (MinIO locally).
    #[arg(long, env = "S3_ENDPOINT", default_value = "http://localhost:9000")]
    s3_endpoint: String,

    /// Object storage bucket.
    #[arg(long, env = "S3_BUCKET", default_value = "eurepraxis")]
    s3_bucket: String,

    #[arg(long, env = "MINIO_ROOT_USER", default_value = "eurepraxis")]
    s3_access_key: String,

    #[arg(
        long,
        env = "MINIO_ROOT_PASSWORD",
        default_value = "changeme-local-only"
    )]
    s3_secret_key: String,
}

#[derive(Subcommand)]
enum ResearchAction {
    /// Start a new investigation: search, retrieve, extract, relate, report.
    Start {
        /// A research question, as a Europe PMC query.
        question: String,

        #[arg(long, default_value = "15")]
        limit: usize,

        /// Use this id instead of generating one. The HTTP API sets it so the
        /// handle it returned is the run the CLI writes.
        #[arg(long)]
        run_id: Option<String>,

        /// Continue a paused investigation. Stages already recorded as done are
        /// not run again. The paused stage runs from the start.
        #[arg(long)]
        resume: bool,

        #[command(flatten)]
        infra: Infra,
    },
    /// Show how far an investigation has got.
    Status {
        research_id: String,

        #[command(flatten)]
        infra: Infra,
    },
    /// Print the report for an investigation.
    Report {
        research_id: String,

        #[command(flatten)]
        infra: Infra,
    },
}

/// The stages of an investigation, in the order they must run.
///
/// Each is a worker that can be run alone; this is the sequence that turns them
/// into one command. Getting the order wrong produces silence rather than an
/// error — extraction with nothing parsed, judgement with nothing embedded —
/// which is the whole reason this exists.
const STAGES: &[(&str, &str)] = &[
    ("parse", "eurepraxis_document.worker"),
    ("extract", "eurepraxis_research.worker"),
    ("methods", "eurepraxis_research.methods"),
    ("embed", "eurepraxis_research.embed"),
    ("relate", "eurepraxis_research.contradictions"),
    ("synthesise", "eurepraxis_research.synthesise"),
    ("limitations", "eurepraxis_research.limitations"),
    ("gaps", "eurepraxis_research.identify"),
    ("problems", "eurepraxis_research.formulate"),
    ("solutions", "eurepraxis_research.solutions"),
    ("hypotheses", "eurepraxis_research.hypotheses"),
    ("experiments", "eurepraxis_research.experiments"),
];

/// Worker stages still to run, in pipeline order.
///
/// `done` holds stage names already recorded as finished, including `ingest`
/// and `report` when those are done. Ingest and the report are not in this list.
fn pending_stage_names(done: &[&str]) -> Vec<&'static str> {
    STAGES
        .iter()
        .map(|(name, _)| *name)
        .filter(|name| !done.contains(name))
        .collect()
}

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    // Load `.env` before clap reads its env-backed arguments, so the file is
    // actually the place configuration lives. A real environment variable still
    // wins, which `dotenvy` guarantees by not overwriting what is already set.
    let _ = dotenvy::dotenv();

    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "eurepraxis=info".into()),
        )
        .with_target(false)
        .init();

    let cli = Cli::parse();

    match cli.command {
        Command::Resolve {
            reference,
            store,
            mongodb_uri,
            database,
        } => {
            resolve(&reference, store, &mongodb_uri, &database, cli.json).await?;
        }
        Command::Research { action } => match action {
            ResearchAction::Start {
                question,
                limit,
                run_id,
                resume,
                infra,
            } => {
                research_start(&question, limit, run_id.as_deref(), resume, &infra).await?;
            }
            ResearchAction::Status { research_id, infra } => {
                research_status(&research_id, &infra).await?;
            }
            ResearchAction::Report { research_id, infra } => {
                research_report(&research_id, &infra).await?;
            }
        },
        Command::Retrieve {
            reference,
            url,
            infra,
        } => {
            retrieve(&reference, url.as_deref(), &infra).await?;
        }
        Command::Explain { id, infra } => {
            explain(&id, &infra, cli.json).await?;
        }
        Command::Search { query, limit } => {
            search(&query, limit, cli.json).await?;
        }
        Command::Ingest {
            query,
            limit,
            infra,
        } => {
            ingest(&query, limit, &infra).await?;
            println!("next: `uv run python -m eurepraxis_document.worker` to parse them.");
        }
        Command::Citations {
            paper,
            limit,
            infra,
        } => {
            citations(paper.as_deref(), limit, &infra).await?;
        }
        Command::Leads { action } => match action {
            LeadAction::List { limit, infra } => leads_list(limit, &infra).await?,
            LeadAction::Ingest { limit, infra } => leads_ingest(limit, &infra).await?,
        },
        Command::Experiments { limit, infra } => {
            experiments(limit, &infra).await?;
        }
        Command::Hypotheses { limit, infra } => {
            hypotheses(limit, &infra).await?;
        }
        Command::Solutions { limit, infra } => {
            solutions(limit, &infra).await?;
        }
        Command::Problems { limit, infra } => {
            problems(limit, &infra).await?;
        }
        Command::Gaps { limit, infra } => {
            gaps(limit, &infra).await?;
        }
        Command::Findings {
            limit,
            independent,
            infra,
        } => {
            findings(limit, independent, &infra).await?;
        }
        Command::Relations {
            stance,
            limit,
            infra,
        } => {
            relations(&stance, limit, &infra).await?;
        }
        Command::Claims {
            paper,
            limit,
            infra,
        } => {
            claims(&paper, limit, &infra, cli.json).await?;
        }
    }

    Ok(())
}

async fn resolve(
    raw: &str,
    store: bool,
    mongodb_uri: &str,
    database: &str,
    as_json: bool,
) -> anyhow::Result<()> {
    let reference: Reference = raw.parse()?;
    tracing::debug!(%reference, "resolving");

    let Some(paper) = Resolver::new(http_client()?).resolve(&reference).await? else {
        anyhow::bail!("no record found for {reference}");
    };

    if store {
        let repository = MongoRepository::connect(mongodb_uri, database).await?;
        let id = repository.upsert_paper(&paper).await?;
        tracing::info!(%id, "stored");
    }

    if as_json {
        println!("{}", serde_json::to_string_pretty(&paper)?);
    } else {
        print_paper(&paper);
    }

    Ok(())
}

async fn retrieve(raw: &str, url: Option<&str>, infra: &Infra) -> anyhow::Result<()> {
    let reference: Reference = raw.parse()?;
    let http = http_client()?;

    let Some(paper) = Resolver::new(http.clone()).resolve(&reference).await? else {
        anyhow::bail!("no record found for {reference}");
    };

    let retriever = FullTextRetriever::new(http);
    let full_text = match url {
        Some(url) => Some(retriever.fetch_url(url).await?),
        None => retriever.retrieve(&paper).await?,
    };

    let Some(full_text) = full_text else {
        anyhow::bail!(
            "no open-access full text found for {reference}; pass --url to fetch a specific document"
        );
    };

    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let paper_id = repository.upsert_paper(&paper).await?;

    let storage = S3Storage::connect(
        &infra.s3_endpoint,
        &infra.s3_bucket,
        &infra.s3_access_key,
        &infra.s3_secret_key,
    )
    .await?;

    let key = full_text.storage_key();
    // Content-addressed, so a document already held is never uploaded twice.
    if storage.exists(&key).await {
        tracing::info!(%key, "already stored");
    } else {
        storage
            .put(&key, full_text.bytes.clone(), &full_text.media_type)
            .await?;
    }

    repository
        .upsert_document(&DocumentRecord {
            content_hash: full_text.content_hash.to_string(),
            paper_id,
            storage_key: key.clone(),
            media_type: full_text.media_type.clone(),
            retrieved_from: full_text.retrieved_from.clone(),
            bytes: full_text.bytes.len() as i64,
            passages: None,
        })
        .await?;

    println!("{}", paper.title);
    println!(
        "  {} bytes of {}",
        full_text.bytes.len(),
        full_text.media_type
    );
    println!("  from    {}", full_text.retrieved_from);
    println!("  stored  {key}");
    println!("  sha256  {}", full_text.content_hash);

    Ok(())
}

async fn search(query: &str, limit: usize, as_json: bool) -> anyhow::Result<()> {
    let papers = EuropePmcAdapter::new(http_client()?)
        .search(query, limit)
        .await?;

    if papers.is_empty() {
        anyhow::bail!("no open-access full text found for {query:?}");
    }

    if as_json {
        println!("{}", serde_json::to_string_pretty(&papers)?);
        return Ok(());
    }

    for paper in &papers {
        let year = paper
            .publication
            .as_ref()
            .and_then(|p| p.year)
            .map(|y| y.to_string())
            .unwrap_or_else(|| "----".into());
        println!("{year}  {}", paper.title);
    }
    println!();
    println!("{} papers with retrievable full text.", papers.len());

    Ok(())
}

/// Search, retrieve and store every paper found, forming a corpus.
///
/// One paper failing is not fatal. A corpus built from what could be retrieved
/// is useful; a run abandoned because one publisher timed out is not.
async fn ingest(query: &str, limit: usize, infra: &Infra) -> anyhow::Result<Vec<String>> {
    let http = http_client()?;
    let papers = EuropePmcAdapter::new(http.clone())
        .search(query, limit)
        .await?;

    if papers.is_empty() {
        anyhow::bail!("no open-access full text found for {query:?}");
    }

    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let storage = S3Storage::connect(
        &infra.s3_endpoint,
        &infra.s3_bucket,
        &infra.s3_access_key,
        &infra.s3_secret_key,
    )
    .await?;
    let retriever = FullTextRetriever::new(http);

    let mut stored: Vec<String> = Vec::new();
    let mut skipped = 0usize;

    for (index, paper) in papers.iter().enumerate() {
        let progress = format!("[{}/{}]", index + 1, papers.len());
        let title: String = paper.title.chars().take(64).collect();

        let full_text = match retriever.retrieve(paper).await {
            Ok(Some(full_text)) => full_text,
            Ok(None) => {
                println!("{progress} no full text  {title}");
                skipped += 1;
                continue;
            }
            Err(e) => {
                tracing::warn!(error = %e, "retrieval failed");
                skipped += 1;
                continue;
            }
        };

        let paper_id = repository.upsert_paper(paper).await?;
        let key = full_text.storage_key();

        if !storage.exists(&key).await {
            storage
                .put(&key, full_text.bytes.clone(), &full_text.media_type)
                .await?;
        }

        repository
            .upsert_document(&DocumentRecord {
                content_hash: full_text.content_hash.to_string(),
                paper_id: paper_id.clone(),
                storage_key: key,
                media_type: full_text.media_type.clone(),
                retrieved_from: full_text.retrieved_from.clone(),
                bytes: full_text.bytes.len() as i64,
                passages: None,
            })
            .await?;

        println!("{progress} {:>7} bytes  {title}", full_text.bytes.len());
        stored.push(paper_id);
    }

    println!();
    println!("stored {} documents, skipped {skipped}.", stored.len());

    Ok(stored)
}

async fn explain(id: &str, infra: &Infra, as_json: bool) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;

    let Some(explained) = repository.explain(id).await? else {
        anyhow::bail!("no record found matching {id}");
    };

    if as_json {
        let value = match &explained {
            Explained::Claim(explanation) => serde_json::to_value(&explanation.claim)?,
            Explained::Experiment(chain) => serde_json::to_value(&chain.experiment)?,
            Explained::Hypothesis(chain) => serde_json::to_value(&chain.hypothesis)?,
            Explained::Solution(chain) => serde_json::to_value(&chain.solution)?,
            Explained::Problem(chain) => serde_json::to_value(&chain.problem)?,
            Explained::Gap(chain) => serde_json::to_value(&chain.gap)?,
            Explained::Finding(chain) => serde_json::to_value(&chain.finding)?,
        };
        println!("{}", serde_json::to_string_pretty(&value)?);
        return Ok(());
    }

    print!("{}", render_explained(&explained));
    Ok(())
}

/// Render whichever node `explain` resolved, using only stored fields.
fn render_explained(explained: &Explained) -> String {
    match explained {
        Explained::Claim(explanation) => render_explanation(explanation),
        Explained::Experiment(chain) => render_experiment_chain(chain),
        Explained::Hypothesis(chain) => render_hypothesis_chain(chain),
        Explained::Solution(chain) => render_solution_chain(chain),
        Explained::Problem(chain) => render_problem_chain(chain),
        Explained::Gap(chain) => render_gap_chain(chain),
        Explained::Finding(chain) => render_finding_chain(chain),
    }
}

fn render_experiment_chain(chain: &ExperimentChain) -> String {
    use std::fmt::Write as _;

    let mut out = String::new();
    let experiment = &chain.experiment;
    let _ = writeln!(out, "[PROPOSAL] {}", experiment.design);
    if let Some(outcome) = &experiment.expected_outcome {
        let _ = writeln!(out, "  expected       {outcome}");
    }
    let _ = writeln!(out);
    let _ = writeln!(out, "BECAUSE this hypothesis:");
    match &chain.hypothesis {
        Some(hypothesis) => {
            let rendered = render_hypothesis_chain(hypothesis);
            for line in rendered.lines() {
                let _ = writeln!(out, "  {line}");
            }
        }
        None => {
            let _ = writeln!(out, "  (the hypothesis this cited is no longer stored)");
        }
    }
    out
}

fn render_hypothesis_chain(chain: &HypothesisChain) -> String {
    use std::fmt::Write as _;

    let mut out = String::new();
    let hypothesis = &chain.hypothesis;
    let _ = writeln!(out, "[HYPOTHESIS] {}", hypothesis.statement);
    if let Some(falsifier) = &hypothesis.would_falsify {
        let _ = writeln!(out, "  would falsify  {falsifier}");
    }
    let _ = writeln!(out);
    let _ = writeln!(out, "BECAUSE this problem:");
    match &chain.problem {
        Some(problem) => {
            let rendered = render_problem_chain(problem);
            for line in rendered.lines() {
                let _ = writeln!(out, "  {line}");
            }
        }
        None => {
            let _ = writeln!(out, "  (the problem this cited is no longer stored)");
        }
    }
    out
}

fn render_solution_chain(chain: &SolutionChain) -> String {
    use std::fmt::Write as _;

    let mut out = String::new();
    let solution = &chain.solution;
    if solution.in_corpus {
        let _ = writeln!(out, "[EVIDENCE] {}", solution.statement);
        if let Some(unresolved) = &solution.unresolved {
            let _ = writeln!(out, "  unresolved     {unresolved}");
        }
        let _ = writeln!(out);
        let _ = writeln!(out, "CITES");
        if chain.claims.is_empty() {
            let _ = writeln!(out, "  (the claims it cited are no longer stored)");
        } else {
            for claim in &chain.claims {
                let _ = writeln!(out, "  {}", claim.statement);
            }
        }
    } else {
        let _ = writeln!(out, "none in this corpus");
    }
    let _ = writeln!(out);
    let _ = writeln!(out, "FOR THIS PROBLEM:");
    match &chain.problem {
        Some(problem) => {
            let _ = writeln!(out, "  {}", problem.problem.statement);
        }
        None => {
            let _ = writeln!(out, "  (the problem this cited is no longer stored)");
        }
    }
    out
}

fn render_problem_chain(chain: &ProblemChain) -> String {
    use std::fmt::Write as _;

    let mut out = String::new();
    let _ = writeln!(out, "[INFERENCE] {}", chain.problem.statement);
    if let Some(question) = &chain.problem.would_address {
        let _ = writeln!(out, "  would address  {question}");
    }
    let _ = writeln!(out);
    let _ = writeln!(out, "BECAUSE this gap:");
    if chain.gaps.is_empty() {
        let _ = writeln!(out, "  (the gap it cited is no longer stored)");
    } else {
        for gap in &chain.gaps {
            let _ = writeln!(out, "  {}", gap.statement);
        }
    }
    render_grounds(&mut out, &chain.limitations, chain.finding.as_ref());
    render_claim_ids(
        &mut out,
        chain
            .finding
            .as_ref()
            .map(|finding| finding.derived_from.as_slice())
            .unwrap_or(&[]),
    );
    out
}

fn render_gap_chain(chain: &GapChain) -> String {
    use std::fmt::Write as _;

    let mut out = String::new();
    let _ = writeln!(out, "[INFERENCE] {}", chain.gap.statement);
    if let Some(next) = &chain.gap.would_close_it {
        let _ = writeln!(out, "  would close it  {next}");
    }
    render_grounds(&mut out, &chain.limitations, chain.finding.as_ref());
    render_claim_ids(
        &mut out,
        chain
            .finding
            .as_ref()
            .map(|finding| finding.derived_from.as_slice())
            .unwrap_or(&[]),
    );
    out
}

fn render_finding_chain(chain: &FindingChain) -> String {
    use std::fmt::Write as _;

    let finding = &chain.finding;
    let mut out = String::new();
    let _ = writeln!(
        out,
        "{} {}",
        bracket_status(&finding.status),
        finding.statement
    );
    if let Some(scope) = &finding.scope {
        let _ = writeln!(out, "  holds for      {scope}");
    }
    let _ = writeln!(
        out,
        "  agreement      {} across {} papers",
        finding.agreement, finding.papers
    );
    if let Some(dissent) = &finding.dissent {
        let _ = writeln!(out, "  dissent        {dissent}");
    }
    if !finding.shared_authors.is_empty() {
        let _ = writeln!(
            out,
            "  shared authors {}",
            finding.shared_authors.join(", ")
        );
    }
    render_claim_ids(&mut out, &finding.derived_from);
    out
}

fn render_grounds(
    out: &mut String,
    limitations: &[eurepraxis_ingestion::store::LimitationRecord],
    finding: Option<&FindingRecord>,
) {
    use std::fmt::Write as _;

    let _ = writeln!(out);
    let _ = writeln!(out, "WHICH FOLLOWS FROM");
    if limitations.is_empty() {
        let _ = writeln!(out, "  (the limitations this cited are no longer stored)");
    } else {
        for limitation in limitations {
            let text = if limitation.quote.is_empty() {
                limitation.statement.as_str()
            } else {
                limitation.quote.as_str()
            };
            let _ = writeln!(out, "  \"{text}\"");
        }
    }

    let _ = writeln!(out);
    match finding {
        Some(finding) => {
            let _ = writeln!(out, "ON FINDING");
            let _ = writeln!(out, "  {}", finding.statement);
        }
        None => {
            let _ = writeln!(out, "ON FINDING");
            let _ = writeln!(out, "  (the finding this cites is no longer stored)");
        }
    }
}

fn render_claim_ids(out: &mut String, claim_ids: &[String]) {
    use std::fmt::Write as _;

    let _ = writeln!(out);
    if claim_ids.is_empty() {
        let _ = writeln!(out, "CLAIMS");
        let _ = writeln!(out, "  (none stored)");
        return;
    }
    let _ = writeln!(out, "CLAIMS");
    for id in claim_ids {
        let _ = writeln!(out, "  {id}");
    }
    let _ = writeln!(out, "`explain <id>` continues to the passage.");
}

fn bracket_status(status: &str) -> String {
    format!("[{}]", status.replace('_', " "))
}

/// Render the chain from a claim back to the document it came from.
///
/// This is the answer to "why did Eurepraxis say this?", so it shows the
/// verbatim source text rather than only asserting that provenance exists.
fn render_explanation(explanation: &Explanation) -> String {
    use std::fmt::Write as _;

    let claim = &explanation.claim;
    let mut out = String::new();

    let _ = writeln!(out, "{} {}", claim.status, claim.statement);
    let _ = writeln!(out);
    let _ = writeln!(out, "BECAUSE the source states, verbatim:");
    let _ = writeln!(out, "  \"{}\"", claim.quote);
    let _ = writeln!(out);

    let _ = writeln!(out, "WHICH APPEARS IN");
    if let Some(location) = &claim.provenance.location {
        if let Some(section) = &location.section {
            let _ = writeln!(out, "  section    {section}");
        }
        if let Some(page) = location.page {
            let _ = writeln!(out, "  page       {page}");
        }
        if let Some(ordinal) = location.passage_ordinal {
            let _ = writeln!(out, "  passage    #{ordinal}");
        }
    }

    if let Some(paper) = &explanation.paper {
        let _ = writeln!(out, "  paper      {}", paper.title);
        if let Some(doi) = &paper.doi {
            let _ = writeln!(out, "  doi        {doi}");
        }
        let _ = writeln!(out, "  provenance {}", paper.source_ids.join(", "));
    }

    if let Some(document) = &explanation.document {
        let _ = writeln!(out, "  retrieved  {}", document.retrieved_from);
    }

    let _ = writeln!(out);
    let _ = writeln!(out, "EXTRACTED BY");
    let _ = writeln!(
        out,
        "  {}",
        claim
            .provenance
            .extracted_by
            .as_deref()
            .unwrap_or("unrecorded")
    );
    if let Some(evidence_type) = &claim.provenance.evidence_type {
        let _ = writeln!(out, "  evidence type {evidence_type}");
    }

    // Stated plainly rather than presented as a score, because the model's
    // self-reported confidence is not yet calibrated against anything.
    let _ = writeln!(
        out,
        "  self-reported confidence {:.2} (uncalibrated)",
        claim.provenance.confidence
    );

    // A claim whose passage has gone is still shown, but never silently: the
    // chain is the product, so a break in it has to be visible.
    if explanation.passage.is_none() {
        let _ = writeln!(out);
        let _ = writeln!(
            out,
            "warning: the passage this claim cites is no longer stored"
        );
    }

    out
}

/// Run an investigation end to end.
///
/// Ingestion runs here; the scientific stages are Python workers, per the
/// language boundary. Each stage is recorded as it finishes, so a run that
/// fails or is interrupted can still be read afterwards — half an hour of work
/// leaving no trace of where it stopped is not operable.
async fn research_start(
    question: &str,
    limit: usize,
    run_id: Option<&str>,
    resume: bool,
    infra: &Infra,
) -> anyhow::Result<()> {
    let generated = new_run_id();
    let run_id = run_id.unwrap_or(generated.as_str());
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let existing = repository.find_run(run_id).await?;
    let done: Vec<String> = if resume {
        let Some(run) = existing.as_ref() else {
            anyhow::bail!("no run {run_id} to resume");
        };
        if matches!(run.status.as_str(), "complete" | "cancelled" | "failed") {
            anyhow::bail!("run {run_id} is {} and cannot be resumed", run.status);
        }
        repository.mark_running(run_id).await?;
        run.stages
            .iter()
            .filter(|stage| stage.status == "done")
            .map(|stage| stage.name.clone())
            .collect()
    } else {
        if existing.is_some() {
            anyhow::bail!("run {run_id} already exists");
        }
        repository.create_run(run_id, question).await?;
        Vec::new()
    };
    let finished: Vec<&str> = done.iter().map(String::as_str).collect();

    println!("{run_id}  {question}");
    println!();

    if !finished.contains(&"ingest") {
        println!("[1/{}] ingest", STAGES.len() + 2);
        let paper_ids = match ingest(question, limit, infra).await {
            Ok(ids) => ids,
            Err(e) => {
                repository
                    .record_stage(run_id, "ingest", "failed", Some(&e.to_string()))
                    .await?;
                repository.finish_run(run_id, "failed").await?;
                return Err(e);
            }
        };
        repository.record_papers(run_id, &paper_ids).await?;
        repository
            .record_stage(
                run_id,
                "ingest",
                "done",
                Some(&format!("{} papers", paper_ids.len())),
            )
            .await?;
    }

    let pending = pending_stage_names(&finished);
    for (index, (name, module)) in STAGES.iter().enumerate() {
        if !pending.contains(name) {
            continue;
        }
        println!();
        println!("[{}/{}] {name}", index + 2, STAGES.len() + 2);

        match run_worker(module, run_id) {
            Ok(()) => repository.record_stage(run_id, name, "done", None).await?,
            Err(e) => {
                // A later stage may still be useful without an earlier one, but
                // not usually, so the run stops and says where.
                repository
                    .record_stage(run_id, name, "failed", Some(&e.to_string()))
                    .await?;
                repository.finish_run(run_id, "failed").await?;
                anyhow::bail!("stage {name} failed: {e}");
            }
        }
    }

    if !finished.contains(&"report") {
        println!();
        println!("[{}/{}] report", STAGES.len() + 2, STAGES.len() + 2);
        run_report(question, run_id)?;
        repository
            .record_stage(run_id, "report", "done", None)
            .await?;
    }
    repository.finish_run(run_id, "complete").await?;

    println!();
    println!("done. `eurepraxis research report {run_id}`");
    Ok(())
}

/// A fresh run id, matching `new_run_id` on the Python side.
///
/// A UUID rather than a timestamp: `run-%Y%m%d-%H%M%S` gave two runs started
/// in the same second the same id, so the second wrote into the first one's
/// run document, and the domain events declare `research_id` as a UUID.
fn new_run_id() -> String {
    uuid::Uuid::new_v4().to_string()
}

/// Arguments for one stage.
///
/// Every stage receives the run id and reads that investigation's papers.
/// A worker started by hand omits the flag and scans the corpus.
fn worker_args(module: &str, run_id: &str) -> Vec<String> {
    vec![
        "run".into(),
        "python".into(),
        "-m".into(),
        module.into(),
        "--run-id".into(),
        run_id.into(),
    ]
}

/// Run a Python worker, streaming its output.
fn run_worker(module: &str, run_id: &str) -> anyhow::Result<()> {
    let status = std::process::Command::new("uv")
        .args(worker_args(module, run_id))
        .status()
        .map_err(|e| anyhow::anyhow!("could not run `uv`: {e}"))?;

    if !status.success() {
        anyhow::bail!("{module} exited with {status}");
    }
    Ok(())
}

fn run_report(question: &str, run_id: &str) -> anyhow::Result<()> {
    let status = std::process::Command::new("uv")
        .args([
            "run",
            "python",
            "-m",
            "eurepraxis_report.worker",
            question,
            "--run",
            run_id,
        ])
        .stdout(std::process::Stdio::null())
        .status()
        .map_err(|e| anyhow::anyhow!("could not run `uv`: {e}"))?;

    if !status.success() {
        anyhow::bail!("report generation exited with {status}");
    }
    Ok(())
}

async fn research_status(run_id: &str, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let Some(run) = repository.find_run(run_id).await? else {
        anyhow::bail!("no run {run_id}");
    };

    println!("{}", render_run(&run));
    Ok(())
}

fn render_run(run: &RunRecord) -> String {
    use std::fmt::Write as _;

    let mut out = String::new();
    let _ = writeln!(out, "{}  {}", run.id, run.question);
    let _ = writeln!(out, "status  {}", run.status);
    let _ = writeln!(out, "papers  {}", run.paper_ids.len());
    let _ = writeln!(out);

    for stage in &run.stages {
        let mark = match stage.status.as_str() {
            "done" => "ok  ",
            "failed" => "FAIL",
            _ => "    ",
        };
        match &stage.detail {
            Some(detail) => {
                let _ = writeln!(out, "  {mark} {:<12} {detail}", stage.name);
            }
            None => {
                let _ = writeln!(out, "  {mark} {}", stage.name);
            }
        }
    }
    out
}

async fn research_report(run_id: &str, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;

    let Some(markdown) = repository.find_report(run_id).await? else {
        anyhow::bail!("no report for {run_id}; has the run finished?");
    };

    println!("{markdown}");
    Ok(())
}

async fn citations(paper: Option<&str>, limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;

    let Some(doi) = paper else {
        // What the corpus is built on without containing: the reading list a
        // bibliography amounts to, ranked by how many papers relied on it.
        let missing = repository.most_cited_missing(limit).await?;
        if missing.is_empty() {
            anyhow::bail!("no citation graph yet; run the graph worker first");
        }

        for work in &missing {
            println!("{}", render_cited_work(work));
        }
        println!();
        println!("{} works cited but not held.", missing.len());
        println!("`python -m eurepraxis_document.graph --expand 25` queues them as leads.");
        return Ok(());
    };

    let Some(found) = repository.find_by_doi(doi).await? else {
        anyhow::bail!("no paper with doi {doi}");
    };
    let citations = repository.citations_of(&found.id, limit).await?;
    if citations.is_empty() {
        anyhow::bail!("no references parsed for {doi}");
    }

    println!("{}", found.title);
    println!();
    for citation in &citations {
        println!("{}", render_citation(citation));
    }
    println!();
    let held = citations
        .iter()
        .filter(|c| c.cited_paper_id.is_some())
        .count();
    println!(
        "{} references, {held} already in the corpus.",
        citations.len()
    );
    Ok(())
}

fn render_citation(citation: &CitationRecord) -> String {
    // "held" marks a reference the corpus already contains, which is what makes
    // the graph navigable rather than merely a list.
    let mark = if citation.cited_paper_id.is_some() {
        "held"
    } else {
        "    "
    };
    let identifier = citation.identifier.as_deref().unwrap_or("-");
    let title = citation.title.as_deref().unwrap_or("");
    format!("  {mark}  {identifier:<38}  {}", truncate(title, 50))
}

fn render_cited_work(work: &CitedWork) -> String {
    let title = work.title.as_deref().unwrap_or("");
    format!(
        "  cited by {:<3}  {:<34}  {}",
        work.count,
        work.reference,
        truncate(title, 44)
    )
}

async fn leads_list(limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let leads = repository.pending_leads(limit).await?;

    if leads.is_empty() {
        anyhow::bail!("no pending leads; harvest some first");
    }

    for lead in &leads {
        println!("{}", render_lead(lead));
    }
    println!();
    println!(
        "{} pending. `eurepraxis leads ingest` to resolve them.",
        leads.len()
    );
    Ok(())
}

fn render_lead(lead: &LeadRecord) -> String {
    let channel = lead.channel.as_deref().unwrap_or(&lead.source);
    let hint = lead.title_hint.as_deref().unwrap_or("");
    format!("{:<6} {:<34} {channel}  {hint}", lead.kind, lead.reference)
}

/// Resolve and retrieve every pending lead.
///
/// Leads enter the corpus by exactly the path a typed reference does, so a
/// paper found on Telegram is indistinguishable afterwards from one found by
/// search — including its provenance.
async fn leads_ingest(limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let leads = repository.pending_leads(limit).await?;

    if leads.is_empty() {
        anyhow::bail!("no pending leads; harvest some first");
    }

    let http = http_client()?;
    let resolver = Resolver::new(http.clone());
    let retriever = FullTextRetriever::new(http);
    let storage = S3Storage::connect(
        &infra.s3_endpoint,
        &infra.s3_bucket,
        &infra.s3_access_key,
        &infra.s3_secret_key,
    )
    .await?;

    let (mut resolved, mut retrieved, mut failed) = (0usize, 0usize, 0usize);

    for (index, lead) in leads.iter().enumerate() {
        let progress = format!("[{}/{}]", index + 1, leads.len());
        let reference: Reference = lead.reference.parse()?;

        let paper = match resolver.resolve(&reference).await {
            Ok(Some(paper)) => paper,
            Ok(None) => {
                println!("{progress} unresolved     {}", lead.reference);
                repository
                    .settle_lead(&lead.id, "unresolved", Some("no provider had a record"))
                    .await?;
                failed += 1;
                continue;
            }
            Err(e) => {
                repository
                    .settle_lead(&lead.id, "failed", Some(&e.to_string()))
                    .await?;
                failed += 1;
                continue;
            }
        };

        let paper_id = repository.upsert_paper(&paper).await?;
        resolved += 1;

        // Most journals are not open access. Metadata is still worth having:
        // it places the paper in the citation graph even when its text cannot
        // be read, and nothing here tries to get around a paywall.
        match retriever.retrieve(&paper).await {
            Ok(Some(full_text)) => {
                let key = full_text.storage_key();
                if !storage.exists(&key).await {
                    storage
                        .put(&key, full_text.bytes.clone(), &full_text.media_type)
                        .await?;
                }
                repository
                    .upsert_document(&DocumentRecord {
                        content_hash: full_text.content_hash.to_string(),
                        paper_id,
                        storage_key: key,
                        media_type: full_text.media_type.clone(),
                        retrieved_from: full_text.retrieved_from.clone(),
                        bytes: full_text.bytes.len() as i64,
                        passages: None,
                    })
                    .await?;
                repository.settle_lead(&lead.id, "retrieved", None).await?;
                retrieved += 1;
                println!("{progress} retrieved      {}", truncate(&paper.title, 58));
            }
            Ok(None) | Err(_) => {
                repository
                    .settle_lead(&lead.id, "metadata-only", Some("no open-access full text"))
                    .await?;
                println!("{progress} metadata only  {}", truncate(&paper.title, 58));
            }
        }
    }

    println!();
    println!("{resolved} resolved, {retrieved} with full text, {failed} unresolved.");
    Ok(())
}

fn truncate(text: &str, width: usize) -> String {
    text.chars().take(width).collect()
}

async fn experiments(limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let found = repository.experiments(limit).await?;

    if found.is_empty() {
        anyhow::bail!("no experiments yet; run the experiments worker first");
    }

    for experiment in &found {
        println!("{}", render_experiment(experiment));
    }
    println!("{} experiments.", found.len());
    Ok(())
}

fn render_experiment(grounded: &GroundedExperiment) -> String {
    use std::fmt::Write as _;

    let experiment = &grounded.experiment;
    let mut out = String::new();
    let _ = writeln!(out, "{}", "-".repeat(76));
    let _ = writeln!(out, "[PROPOSAL] {}", experiment.design);
    if let Some(outcome) = &experiment.expected_outcome {
        let _ = writeln!(out, "  expected       {outcome}");
    }
    match &grounded.hypothesis {
        Some(hypothesis) => {
            let _ = writeln!(out, "  for hypothesis {}", hypothesis.statement);
        }
        None => {
            let _ = writeln!(
                out,
                "  for hypothesis (the hypothesis it cited is no longer stored)"
            );
        }
    }
    let _ = writeln!(out, "  from           {}", experiment.designed_by);
    out
}

async fn hypotheses(limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let found = repository.hypotheses(limit).await?;

    if found.is_empty() {
        anyhow::bail!("no hypotheses yet; run the hypotheses worker first");
    }

    for hypothesis in &found {
        println!("{}", render_hypothesis(hypothesis));
    }
    println!("{} hypotheses.", found.len());
    Ok(())
}

fn render_hypothesis(grounded: &GroundedHypothesis) -> String {
    use std::fmt::Write as _;

    let hypothesis = &grounded.hypothesis;
    let mut out = String::new();
    let _ = writeln!(out, "{}", "-".repeat(76));
    let _ = writeln!(out, "[HYPOTHESIS] {}", hypothesis.statement);
    if let Some(falsifier) = &hypothesis.would_falsify {
        let _ = writeln!(out, "  would falsify  {falsifier}");
    }
    match &grounded.problem {
        Some(problem) => {
            let _ = writeln!(out, "  for problem    {}", problem.statement);
        }
        None => {
            let _ = writeln!(
                out,
                "  for problem    (the problem it cited is no longer stored)"
            );
        }
    }
    let _ = writeln!(out, "  from           {}", hypothesis.hypothesised_by);
    out
}

async fn solutions(limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let found = repository.solutions(limit).await?;

    if found.is_empty() {
        anyhow::bail!("no solutions yet; run the solutions worker first");
    }

    for solution in &found {
        println!("{}", render_solution(solution));
    }
    println!("{} solutions.", found.len());
    Ok(())
}

fn render_solution(grounded: &GroundedSolution) -> String {
    use std::fmt::Write as _;

    let solution = &grounded.solution;
    let mut out = String::new();
    let _ = writeln!(out, "{}", "-".repeat(76));
    if solution.in_corpus {
        let _ = writeln!(out, "[EVIDENCE] {}", solution.statement);
        if let Some(unresolved) = &solution.unresolved {
            let _ = writeln!(out, "  unresolved     {unresolved}");
        }
    } else {
        let _ = writeln!(out, "none in this corpus");
    }
    match &grounded.problem {
        Some(problem) => {
            let _ = writeln!(out, "  for problem    {}", problem.statement);
        }
        None => {
            let _ = writeln!(
                out,
                "  for problem    (the problem it cited is no longer stored)"
            );
        }
    }
    let _ = writeln!(out, "  from           {}", solution.surveyed_by);
    out
}

async fn problems(limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let found = repository.problems(limit).await?;

    if found.is_empty() {
        anyhow::bail!("no problems yet; run the formulate worker first");
    }

    for problem in &found {
        println!("{}", render_problem(problem));
    }
    println!("{} problems.", found.len());

    Ok(())
}

/// Render a problem together with the gap it was derived from.
///
/// A problem appears in no paper. The gap underneath it is what a reader uses
/// to judge the inference, so a missing gap is stated rather than omitted.
fn render_problem(grounded: &GroundedProblem) -> String {
    use std::fmt::Write as _;

    let problem = &grounded.problem;
    let mut out = String::new();

    let _ = writeln!(out, "{}", "-".repeat(76));
    let _ = writeln!(out, "[INFERENCE] {}", problem.statement);

    if let Some(question) = &problem.would_address {
        let _ = writeln!(out, "  would address  {question}");
    }

    if grounded.gaps.is_empty() {
        let _ = writeln!(
            out,
            "  because gap    (the gap it cited is no longer stored)"
        );
    } else {
        for gap in &grounded.gaps {
            let _ = writeln!(out, "  because gap    {}", gap.statement);
        }
    }

    let _ = writeln!(out, "  from           {}", problem.formulated_by);
    out
}

async fn gaps(limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let found = repository.gaps(limit).await?;

    if found.is_empty() {
        anyhow::bail!("no gaps yet; run the identify worker first");
    }

    for gap in &found {
        println!("{}", render_gap(gap));
    }
    println!("{} gaps.", found.len());

    Ok(())
}

/// Render a gap together with the grounds it was derived from.
///
/// A gap appears in no paper, which makes it the first output that could be
/// invented outright. Showing the papers' own stated limitations underneath it
/// is what makes it checkable rather than merely plausible.
fn render_gap(grounded: &GroundedGap) -> String {
    use std::fmt::Write as _;

    let gap = &grounded.gap;
    let mut out = String::new();

    let _ = writeln!(out, "{}", "-".repeat(76));
    let _ = writeln!(out, "[INFERENCE] {}", gap.statement);

    if let Some(next) = &gap.would_close_it {
        let _ = writeln!(out, "  would close it  {next}");
    }

    if let Some(finding) = &grounded.finding {
        let _ = writeln!(out, "  against         {}", finding.statement);
    }

    if grounded.limitations.is_empty() {
        // Never silently: an ungrounded gap is the failure this layer exists
        // to avoid, so a missing ground is stated outright.
        let _ = writeln!(
            out,
            "  grounds         (the limitations it cited are no longer stored)"
        );
    } else {
        let _ = writeln!(out, "  because papers state:");
        for limitation in &grounded.limitations {
            let _ = writeln!(out, "    - {}", limitation.statement);
        }
    }

    let _ = writeln!(out, "  from            {}", gap.identified_by);
    out
}

async fn findings(limit: i64, independent_only: bool, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let found = repository.findings(limit, independent_only).await?;

    if found.is_empty() {
        anyhow::bail!("no findings yet; run the synthesise worker first");
    }

    for finding in &found {
        println!("{}", render_finding(finding));
    }
    println!("{} findings.", found.len());

    Ok(())
}

/// Render what the literature holds, and how well supported it actually is.
fn render_finding(finding: &FindingRecord) -> String {
    use std::fmt::Write as _;

    let mut out = String::new();
    let _ = writeln!(out, "{}", "-".repeat(76));
    let _ = writeln!(out, "[ESTABLISHED FINDING] {}", finding.statement);

    if let Some(scope) = &finding.scope {
        let _ = writeln!(out, "  holds for  {scope}");
    }

    // Corroboration is only worth what its independence is worth: papers
    // sharing an author are not separate witnesses, and a count that hides
    // that overstates how well established the finding is.
    let support = if finding.independent {
        format!("{} papers, no shared authors", finding.papers)
    } else {
        format!(
            "{} papers, {} author(s) appearing in more than one: {}",
            finding.papers,
            finding.shared_authors.len(),
            finding.shared_authors.join(", ")
        )
    };
    let _ = writeln!(out, "  support    {support}");
    let _ = writeln!(
        out,
        "  agreement  {} across {} claims",
        finding.agreement,
        finding.derived_from.len()
    );

    // Dissent is shown, never folded into the statement: a finding that hides
    // what one paper disputes is a summary, not evidence.
    if let Some(dissent) = &finding.dissent {
        let _ = writeln!(out, "  dissent    {dissent}");
    }

    let _ = writeln!(out, "  from       {}", finding.synthesised_by);
    out
}

async fn relations(stance: &str, limit: i64, infra: &Infra) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let found = repository.relations(stance, limit).await?;

    if found.is_empty() {
        anyhow::bail!("no {stance} relations found");
    }

    for relation in &found {
        println!("{}", render_relation(relation));
    }
    println!("{} relations.", found.len());

    Ok(())
}

/// Render a judged relationship between two papers' claims.
///
/// Both claims are shown in full with their papers named, because the judgement
/// is only worth as much as a reader's ability to check it.
fn render_relation(resolved: &ResolvedRelation) -> String {
    use std::fmt::Write as _;

    let relation = &resolved.relation;
    let mut out = String::new();

    let _ = writeln!(out, "{}", "-".repeat(76));
    let _ = writeln!(
        out,
        "{}   similarity {:.3}   confidence {:.2}",
        relation.stance.to_uppercase(),
        relation.similarity,
        relation.confidence
    );

    for (label, claim, paper) in [
        ("A", &resolved.claim_a, &resolved.paper_a),
        ("B", &resolved.claim_b, &resolved.paper_b),
    ] {
        match claim {
            Some(claim) => {
                let _ = writeln!(out, "  {label}: {}", claim.statement);
                let short: String = claim.id.chars().take(8).collect();
                let title = paper
                    .as_ref()
                    .map(|p| p.title.as_str())
                    .unwrap_or("unknown paper");
                let _ = writeln!(out, "     {short}  {title}");
            }
            // Shown rather than skipped: a relation whose claim has gone is a
            // broken link, and the chain is the product.
            None => {
                let _ = writeln!(out, "  {label}: (claim no longer stored)");
            }
        }
    }

    let _ = writeln!(out, "  why: {}", relation.reasoning);
    out
}

async fn claims(paper: &str, limit: i64, infra: &Infra, as_json: bool) -> anyhow::Result<()> {
    let repository = MongoRepository::connect(&infra.mongodb_uri, &infra.database).await?;
    let claims = repository.claims_for(paper, limit).await?;

    if claims.is_empty() {
        anyhow::bail!("no claims found for {paper}");
    }

    if as_json {
        println!("{}", serde_json::to_string_pretty(&claims)?);
        return Ok(());
    }

    for claim in &claims {
        // A short prefix is enough to pass back to `explain`.
        let short: String = claim.id.chars().take(8).collect();
        let location = claim
            .provenance
            .location
            .as_ref()
            .and_then(|l| l.page)
            .map(|p| format!("p.{p}"))
            .unwrap_or_else(|| "-".into());

        println!("{short}  {:<5}  {}", location, claim.statement);
    }
    println!();
    println!(
        "{} claims. `eurepraxis explain <id>` for any of them.",
        claims.len()
    );

    Ok(())
}

fn http_client() -> anyhow::Result<reqwest::Client> {
    Ok(reqwest::Client::builder()
        .user_agent(concat!("eurepraxis/", env!("CARGO_PKG_VERSION")))
        .timeout(Duration::from_secs(120))
        .build()?)
}

fn print_paper(paper: &Paper) {
    println!("{}", paper.title);

    if !paper.authors.is_empty() {
        let names: Vec<&str> = paper.authors.iter().map(|a| a.full_name.as_str()).collect();
        println!("  {}", names.join(", "));
    }

    if let Some(publication) = &paper.publication {
        match publication.year {
            Some(year) => println!("  {} ({year})", publication.venue),
            None => println!("  {}", publication.venue),
        }
    }

    if let Some(doi) = &paper.doi {
        println!("  doi:{doi}");
    }

    // Provenance is not decoration: it records every provider this record came
    // from, which is the first link of the evidence chain.
    let sources: Vec<&str> = paper
        .sources
        .iter()
        .map(|s| s.external_id.as_str())
        .collect();
    println!("  sources: {}", sources.join(", "));

    if let Some(abstract_text) = &paper.abstract_text {
        println!();
        println!("{abstract_text}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use eurepraxis_ingestion::store::{
        ClaimRecord, DocumentRecord, LocationRecord, PaperDocument, ProvenanceRecord,
    };

    fn explanation(passage_missing: bool) -> Explanation {
        Explanation {
            claim: ClaimRecord {
                id: "claim-1".into(),
                passage_id: "p-1".into(),
                document_id: "d-1".into(),
                paper_id: "paper-1".into(),
                statement: "Attention maps a query to an output.".into(),
                quote: "mapping a query ... to an output".into(),
                status: eurepraxis_core::EpistemicStatus::Evidence,
                provenance: ProvenanceRecord {
                    source: "doi:10.48550/arxiv.1706.03762".into(),
                    location: Some(LocationRecord {
                        section: Some("3.2 Attention".into()),
                        page: Some(3),
                        passage_ordinal: Some(53),
                    }),
                    evidence_type: Some("theoretical".into()),
                    confidence: 1.0,
                    extracted_by: Some("extract_claims@0.2.0 via gemini/x".into()),
                },
            },
            passage: None,
            document: Some(DocumentRecord {
                content_hash: "d-1".into(),
                paper_id: "paper-1".into(),
                storage_key: "documents/d-1.pdf".into(),
                media_type: "application/pdf".into(),
                retrieved_from: "https://arxiv.org/pdf/1706.03762".into(),
                bytes: 1,
                passages: Some(195),
            }),
            paper: if passage_missing {
                None
            } else {
                Some(PaperDocument {
                    id: "paper-1".into(),
                    title: "Attention Is All You Need".into(),
                    doi: Some("10.48550/arxiv.1706.03762".into()),
                    abstract_text: None,
                    authors: vec![],
                    venue: Some("arXiv".into()),
                    year: Some(2017),
                    source_ids: vec!["doi:10.48550/arxiv.1706.03762".into()],
                })
            },
        }
    }

    #[test]
    fn an_explanation_shows_the_verbatim_source_not_just_a_citation() {
        let rendered = render_explanation(&explanation(false));

        assert!(rendered.contains("mapping a query ... to an output"));
        assert!(rendered.contains("BECAUSE the source states, verbatim:"));
    }

    #[test]
    fn an_explanation_locates_the_claim_precisely() {
        let rendered = render_explanation(&explanation(false));

        assert!(rendered.contains("3.2 Attention"));
        assert!(rendered.contains("page       3"));
        assert!(rendered.contains("passage    #53"));
        assert!(rendered.contains("10.48550/arxiv.1706.03762"));
    }

    #[test]
    fn an_explanation_names_what_produced_the_claim() {
        let rendered = render_explanation(&explanation(false));

        assert!(rendered.contains("extract_claims@0.2.0 via gemini/x"));
    }

    #[test]
    fn the_epistemic_label_leads_the_output() {
        let rendered = render_explanation(&explanation(false));

        assert!(rendered.starts_with("[EVIDENCE] "));
    }

    #[test]
    fn confidence_is_labelled_uncalibrated_rather_than_shown_as_a_score() {
        let rendered = render_explanation(&explanation(false));

        assert!(rendered.contains("uncalibrated"));
    }

    #[test]
    fn a_broken_chain_is_reported_rather_than_rendered_as_if_intact() {
        // The chain is the product; a gap in it must never pass silently.
        let rendered = render_explanation(&explanation(false));

        assert!(rendered.contains("no longer stored"));
    }
}

#[cfg(test)]
mod relation_tests {
    use super::*;
    use eurepraxis_ingestion::store::{ClaimRecord, ProvenanceRecord, RelationRecord};

    fn claim(id: &str, statement: &str) -> ClaimRecord {
        ClaimRecord {
            id: id.into(),
            passage_id: "p".into(),
            document_id: "d".into(),
            paper_id: "paper".into(),
            statement: statement.into(),
            quote: "q".into(),
            status: eurepraxis_core::EpistemicStatus::Evidence,
            provenance: ProvenanceRecord {
                source: "doi:x".into(),
                location: None,
                evidence_type: None,
                confidence: 1.0,
                extracted_by: None,
            },
        }
    }

    fn resolved(claim_b: Option<ClaimRecord>) -> ResolvedRelation {
        ResolvedRelation {
            relation: RelationRecord {
                id: "a::b".into(),
                claim_a: "a".into(),
                claim_b: "b".into(),
                paper_a: "p1".into(),
                paper_b: "p2".into(),
                stance: "contradicts".into(),
                reasoning: "one denies the other".into(),
                confidence: 0.9,
                similarity: 0.945,
                judged_by: "find_contradictions@0.2.0 via gemini/x".into(),
            },
            claim_a: Some(claim("aaaaaaaa11", "Hydroxyurea raises fetal hemoglobin.")),
            claim_b,
            paper_a: None,
            paper_b: None,
        }
    }

    #[test]
    fn a_relation_shows_both_claims_so_a_reader_can_check_it() {
        let rendered = render_relation(&resolved(Some(claim(
            "bbbbbbbb22",
            "Hydroxyurea does not raise fetal hemoglobin.",
        ))));

        assert!(rendered.contains("Hydroxyurea raises fetal hemoglobin."));
        assert!(rendered.contains("Hydroxyurea does not raise fetal hemoglobin."));
        assert!(rendered.contains("one denies the other"));
        assert!(rendered.contains("CONTRADICTS"));
    }

    #[test]
    fn a_missing_claim_is_reported_rather_than_quietly_omitted() {
        // A relation whose claim has gone is a broken link, and the chain is
        // the product.
        let rendered = render_relation(&resolved(None));

        assert!(rendered.contains("no longer stored"));
    }
}

#[cfg(test)]
mod run_tests {
    use super::*;
    use eurepraxis_ingestion::store::{RunRecord, StageRecord};

    fn stage(name: &str, status: &str, detail: Option<&str>) -> StageRecord {
        StageRecord {
            name: name.into(),
            status: status.into(),
            detail: detail.map(str::to_string),
        }
    }

    #[test]
    fn a_run_shows_where_it_stopped() {
        // Half an hour of work that leaves no trace of where it failed is not
        // operable, so a failed stage is named rather than merely absent.
        let run = RunRecord {
            id: "run-1".into(),
            question: "sickle cell AND hydroxyurea".into(),
            status: "failed".into(),
            paper_ids: vec!["p1".into(), "p2".into()],
            stages: vec![
                stage("ingest", "done", Some("2 papers")),
                stage("parse", "done", None),
                stage("extract", "failed", Some("quota exhausted")),
            ],
        };

        let rendered = render_run(&run);

        assert!(rendered.contains("status  failed"));
        assert!(rendered.contains("papers  2"));
        assert!(rendered.contains("FAIL extract"));
        assert!(rendered.contains("quota exhausted"));
        assert!(rendered.contains("ok   ingest"));
    }

    #[test]
    fn the_stages_are_ordered_so_each_has_what_it_needs() {
        // Out of order these fail silently rather than loudly: extraction with
        // nothing parsed, judgement with nothing embedded.
        let names: Vec<&str> = STAGES.iter().map(|(name, _)| *name).collect();

        assert_eq!(
            names,
            vec![
                "parse",
                "extract",
                "methods",
                "embed",
                "relate",
                "synthesise",
                "limitations",
                "gaps",
                "problems",
                "solutions",
                "hypotheses",
                "experiments"
            ]
        );
    }

    #[test]
    fn resume_skips_stages_already_recorded_done() {
        // A pause saves the stages that finished. Resume runs the rest, and
        // the paused stage starts over because it was not recorded done.
        let names = pending_stage_names(&["parse", "extract"]);

        assert_eq!(names[0], "methods");
        assert!(!names.contains(&"parse"));
        assert!(!names.contains(&"extract"));
        assert!(names.contains(&"experiments"));
    }

    #[test]
    fn a_problem_renders_the_gap_it_cites_and_names_a_missing_one() {
        use eurepraxis_ingestion::store::{GapRecord, ProblemRecord};

        let present = render_problem(&GroundedProblem {
            problem: ProblemRecord {
                id: "g1:problem:0".into(),
                gap_id: "g1".into(),
                finding_id: "f1".into(),
                statement: "Does the rise persist past a year?".into(),
                would_address: Some("Whether it is present after twelve months.".into()),
                status: "INFERENCE".into(),
                gap_ids: vec!["g1".into()],
                formulated_by: "formulate_problems@0.1.0 via m/n".into(),
            },
            gaps: vec![GapRecord {
                id: "g1".into(),
                finding_id: "f1".into(),
                statement: "Whether the rise persists beyond a year is unestablished.".into(),
                would_close_it: None,
                confidence: 0.8,
                status: "INFERENCE".into(),
                limitation_ids: vec!["l1".into()],
                relation_ids: vec![],
                identified_by: "identify_gaps@0.2.0 via m/n".into(),
            }],
        });

        assert!(present.contains("[INFERENCE] Does the rise persist past a year?"));
        assert!(present.contains("Whether the rise persists beyond a year is unestablished."));
        assert!(present.contains("Whether it is present after twelve months."));

        let missing = render_problem(&GroundedProblem {
            problem: ProblemRecord {
                id: "g9:problem:0".into(),
                gap_id: "g9".into(),
                finding_id: "f1".into(),
                statement: "Does the rise persist past a year?".into(),
                would_address: None,
                status: "INFERENCE".into(),
                gap_ids: vec!["g9".into()],
                formulated_by: "formulate_problems@0.1.0 via m/n".into(),
            },
            gaps: vec![],
        });

        assert!(missing.contains("the gap it cited is no longer stored"));
    }

    #[test]
    fn explaining_a_problem_shows_the_gap_and_the_limitation_quote() {
        use eurepraxis_ingestion::store::{
            FindingRecord, GapRecord, LimitationRecord, ProblemRecord,
        };

        let chain = ProblemChain {
            problem: ProblemRecord {
                id: "g1:problem:0".into(),
                gap_id: "g1".into(),
                finding_id: "f1".into(),
                statement: "Does the rise persist past a year?".into(),
                would_address: Some("Whether it is present after twelve months.".into()),
                status: "INFERENCE".into(),
                gap_ids: vec!["g1".into()],
                formulated_by: "formulate_problems@0.1.0 via m/n".into(),
            },
            gaps: vec![GapRecord {
                id: "g1".into(),
                finding_id: "f1".into(),
                statement: "Whether the rise persists beyond a year is unestablished.".into(),
                would_close_it: None,
                confidence: 0.8,
                status: "INFERENCE".into(),
                limitation_ids: vec!["l1".into()],
                relation_ids: vec![],
                identified_by: "identify_gaps@0.2.0 via m/n".into(),
            }],
            limitations: vec![LimitationRecord {
                id: "l1".into(),
                paper_id: "p1".into(),
                statement: "Follow-up did not exceed twelve months.".into(),
                quote: "Follow-up did not exceed twelve months.".into(),
            }],
            finding: Some(FindingRecord {
                id: "f1".into(),
                statement: "Hydroxyurea raises fetal hemoglobin.".into(),
                scope: None,
                agreement: "full".into(),
                dissent: None,
                status: "ESTABLISHED_FINDING".into(),
                derived_from: vec!["c1".into()],
                paper_ids: vec!["p1".into()],
                papers: 2,
                shared_authors: vec![],
                independent: true,
                synthesised_by: "synthesise_finding@0.2.0 via m/n".into(),
            }),
        };

        let rendered = render_problem_chain(&chain);
        assert!(rendered.contains("Does the rise persist past a year?"));
        assert!(rendered.contains("Whether the rise persists beyond a year is unestablished."));
        assert!(rendered.contains("Follow-up did not exceed twelve months."));
        assert!(rendered.contains("c1"));
        assert!(rendered.contains("`explain <id>` continues to the passage."));

        let missing = render_problem_chain(&ProblemChain {
            gaps: vec![],
            limitations: vec![],
            finding: None,
            ..chain
        });
        assert!(missing.contains("the gap it cited is no longer stored"));
        assert!(missing.contains("the limitations this cited are no longer stored"));
        assert!(missing.contains("the finding this cites is no longer stored"));
    }

    #[test]
    fn explaining_a_hypothesis_names_the_problem_or_says_it_is_missing() {
        use eurepraxis_ingestion::store::HypothesisRecord;

        let missing = render_hypothesis_chain(&HypothesisChain {
            hypothesis: HypothesisRecord {
                id: "p1:hypothesis:0".into(),
                problem_id: "p1".into(),
                statement: "The rise falls back within two years.".into(),
                would_falsify: Some("Levels still elevated two years later.".into()),
                testable: true,
                status: "HYPOTHESIS".into(),
                hypothesised_by: "generate_hypotheses@0.2.0 via m/n".into(),
            },
            problem: None,
        });

        assert!(missing.contains("[HYPOTHESIS] The rise falls back within two years."));
        assert!(missing.contains("Levels still elevated two years later."));
        assert!(missing.contains("the problem this cited is no longer stored"));
    }

    #[test]
    fn explaining_an_experiment_names_the_hypothesis_or_says_it_is_missing() {
        use eurepraxis_ingestion::store::ExperimentRecord;

        let missing = render_experiment_chain(&ExperimentChain {
            experiment: ExperimentRecord {
                id: "h1:experiment:0".into(),
                hypothesis_id: "h1".into(),
                design: "Measure fetal hemoglobin two years after stopping.".into(),
                expected_outcome: Some("Levels no longer elevated.".into()),
                status: "PROPOSAL".into(),
                designed_by: "design_experiments@0.1.0 via m/n".into(),
            },
            hypothesis: None,
        });

        assert!(missing.contains("[PROPOSAL] Measure fetal hemoglobin two years after stopping."));
        assert!(missing.contains("Levels no longer elevated."));
        assert!(missing.contains("the hypothesis this cited is no longer stored"));
    }

    #[test]
    fn every_stage_names_a_real_worker_module() {
        for (_, module) in STAGES {
            assert!(module.starts_with("eurepraxis_"), "{module}");
            assert!(module.contains('.'), "{module}");
        }
    }

    #[test]
    fn a_run_id_is_a_uuid_the_domain_events_can_read() {
        let id = new_run_id();
        assert!(uuid::Uuid::parse_str(&id).is_ok(), "not a uuid: {id}");
        assert_eq!(id.len(), 36);
    }

    #[test]
    fn two_runs_started_in_the_same_second_do_not_collide() {
        // The reason this stopped being a timestamp: the old id gave both the
        // same handle, and the second run wrote into the first one's document.
        let ids: std::collections::HashSet<String> = (0..1000).map(|_| new_run_id()).collect();
        assert_eq!(ids.len(), 1000);
    }

    #[test]
    fn a_stage_command_names_the_run() {
        // Without the run id the worker reads every paper in the database.
        // Methods did that for a one-paper investigation.
        let args = worker_args("eurepraxis_research.methods", "run-20261008-193651");

        assert_eq!(
            args.join(" "),
            "run python -m eurepraxis_research.methods --run-id run-20261008-193651"
        );
    }
}
