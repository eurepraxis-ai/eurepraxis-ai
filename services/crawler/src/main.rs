//! Fetch a page, print it, and follow its links within the crawl policy.
//!
//! Usage: `eurepraxis-crawler https://example.org/papers/`

use std::collections::HashSet;
use std::time::Duration;

use anyhow::Context;
use eurepraxis_crawler::{CrawlPolicy, extract_links, robots_allows};
use url::Url;

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "eurepraxis=info".into()),
        )
        .with_target(false)
        .init();

    let seed = std::env::args()
        .nth(1)
        .context("usage: eurepraxis-crawler <url>")?;
    let seed = Url::parse(&seed)?;
    let policy = CrawlPolicy::default();
    let client = reqwest::Client::builder()
        .user_agent(policy.user_agent.clone())
        .timeout(Duration::from_secs(30))
        .build()?;

    if policy.respect_robots_txt {
        let mut robots_url = seed.clone();
        robots_url.set_path("/robots.txt");
        robots_url.set_query(None);
        if let Ok(response) = client.get(robots_url).send().await
            && response.status().is_success()
            && let Ok(body) = response.text().await
            && !robots_allows(&body, seed.path(), "eurepraxis")
        {
            anyhow::bail!("robots.txt disallows {}", seed.path());
        }
    }

    let mut seen = HashSet::new();
    let mut queue = vec![(seed, 0u8)];

    while let Some((url, depth)) = queue.pop() {
        if depth > policy.max_depth || !seen.insert(url.clone()) {
            continue;
        }

        let html = match client.get(url.clone()).send().await {
            Ok(response) if response.status().is_success() => match response.text().await {
                Ok(body) => body,
                Err(error) => {
                    tracing::warn!(%url, %error, "body was not text");
                    continue;
                }
            },
            Ok(response) => {
                tracing::warn!(%url, status = %response.status(), "fetch failed");
                continue;
            }
            Err(error) => {
                tracing::warn!(%url, %error, "fetch failed");
                continue;
            }
        };

        println!("{url}");
        if depth == policy.max_depth {
            continue;
        }
        for link in extract_links(&html, &url) {
            queue.push((link, depth + 1));
        }
        tokio::time::sleep(Duration::from_millis(policy.delay_ms)).await;
    }

    Ok(())
}
