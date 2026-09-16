//! `eurepraxis` — the terminal interface to the research operating system.

use std::time::Duration;

use clap::{Parser, Subcommand};
use eurepraxis_core::model::Paper;
use eurepraxis_ingestion::{MongoRepository, Reference, Resolver};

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
    /// Explain why a conclusion was reached, by traversing the evidence chain.
    Explain {
        /// Id of a gap, problem or hypothesis.
        id: String,
    },
}

#[derive(Subcommand)]
enum ResearchAction {
    /// Start a new investigation from a seed reference or question.
    Start { seed: String },
    /// Show the status of a running investigation.
    Status { research_id: String },
    /// Render the report for a completed investigation.
    Report { research_id: String },
}

#[tokio::main]
async fn main() -> anyhow::Result<()> {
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
            ResearchAction::Start { seed } => {
                tracing::info!(%seed, "research start: not yet implemented");
            }
            ResearchAction::Status { research_id } => {
                tracing::info!(%research_id, "research status: not yet implemented");
            }
            ResearchAction::Report { research_id } => {
                tracing::info!(%research_id, "research report: not yet implemented");
            }
        },
        Command::Explain { id } => {
            tracing::info!(%id, "explain: not yet implemented");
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

    let http = reqwest::Client::builder()
        .user_agent(concat!("eurepraxis/", env!("CARGO_PKG_VERSION")))
        .timeout(Duration::from_secs(30))
        .build()?;

    let Some(paper) = Resolver::new(http).resolve(&reference).await? else {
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
