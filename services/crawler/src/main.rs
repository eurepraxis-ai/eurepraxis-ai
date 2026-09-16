//! Crawler worker entrypoint.

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing::info!("eurepraxis-crawler worker starting");
    Ok(())
}
