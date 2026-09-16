//! Crawler: web and article retrieval for sources without a structured API.
//!
//! Pairs with Trafilatura/Playwright on the Python side for extraction that
//! needs a browser; this crate handles fetching, politeness and HTML parsing.

use url::Url;

/// Politeness configuration applied per host.
#[derive(Debug, Clone)]
pub struct CrawlPolicy {
    pub user_agent: String,
    pub delay_ms: u64,
    pub max_depth: u8,
    pub respect_robots_txt: bool,
}

impl Default for CrawlPolicy {
    fn default() -> Self {
        Self {
            user_agent: concat!("eurepraxis/", env!("CARGO_PKG_VERSION")).to_string(),
            delay_ms: 1_000,
            max_depth: 2,
            respect_robots_txt: true,
        }
    }
}

/// Extract absolute, http(s)-scheme links from a fetched HTML page.
pub fn extract_links(html: &str, base: &Url) -> Vec<Url> {
    let document = scraper::Html::parse_document(html);
    let selector = scraper::Selector::parse("a[href]").expect("static selector");
    document
        .select(&selector)
        .filter_map(|el| el.value().attr("href"))
        .filter_map(|href| base.join(href).ok())
        .filter(|u| matches!(u.scheme(), "http" | "https"))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_and_resolves_relative_links() {
        let base = Url::parse("https://example.org/papers/").unwrap();
        let html = r#"<a href="a.pdf">a</a><a href="mailto:x@y.z">skip</a>"#;
        let links = extract_links(html, &base);
        assert_eq!(links.len(), 1);
        assert_eq!(links[0].as_str(), "https://example.org/papers/a.pdf");
    }
}
