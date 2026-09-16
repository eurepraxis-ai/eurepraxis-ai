//! `eurepraxis` — the terminal interface to the research operating system.

use clap::{Parser, Subcommand};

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
    Resolve { reference: String },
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

fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "eurepraxis=info".into()),
        )
        .init();

    let cli = Cli::parse();

    // Phase 1 scaffold: the CLI surface is defined, the orchestrator behind it
    // is not yet wired. See docs/ROADMAP.md.
    match cli.command {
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
        Command::Resolve { reference } => {
            tracing::info!(%reference, "resolve: not yet implemented");
        }
        Command::Explain { id } => {
            tracing::info!(%id, "explain: not yet implemented");
        }
    }

    Ok(())
}
