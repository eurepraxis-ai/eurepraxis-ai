//! Ingestion worker entrypoint.

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing::info!("eurepraxis-ingestion worker starting");
    Ok(())
}
