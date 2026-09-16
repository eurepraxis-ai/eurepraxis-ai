//! `eurepraxis` — the terminal interface to the research operating system.

use std::time::Duration;

use clap::{Parser, Subcommand};
use eurepraxis_core::model::Paper;
use eurepraxis_ingestion::store::DocumentRecord;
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
    /// Explain why a conclusion was reached, by traversing the evidence chain.
    Explain {
        /// Id of a gap, problem or hypothesis.
        id: String,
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
    /// Start a new investigation from a seed reference or question.
    Start { seed: String },
    /// Show the status of a running investigation.
    Status { research_id: String },
    /// Render the report for a completed investigation.
    Report { research_id: String },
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
        Command::Retrieve {
            reference,
            url,
            infra,
        } => {
            retrieve(&reference, url.as_deref(), &infra).await?;
        }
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
