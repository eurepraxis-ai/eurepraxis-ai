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

/// Whether `robots.txt` allows `agent` to fetch `path`.
///
/// An empty file allows everything. A group for `*` applies when the file
/// names no group for this agent. The first matching rule in that group wins.
pub fn robots_allows(robots: &str, path: &str, agent: &str) -> bool {
    let mut applies = false;
    let mut saw_agent = false;
    let mut decision: Option<bool> = None;

    for raw in robots.lines() {
        let line = raw.split('#').next().unwrap_or("").trim();
        if line.is_empty() {
            continue;
        }
        let Some((key, value)) = line.split_once(':') else {
            continue;
        };
        let key = key.trim().to_ascii_lowercase();
        let value = value.trim();
        if key == "user-agent" {
            if saw_agent && applies && decision.is_some() {
                break;
            }
            let named = value.eq_ignore_ascii_case(agent) || value == "*";
            if value.eq_ignore_ascii_case(agent) {
                applies = true;
                saw_agent = true;
            } else if value == "*" && !saw_agent {
                applies = true;
            } else if !named {
                applies = false;
            }
            continue;
        }
        if !applies || (key != "allow" && key != "disallow") || decision.is_some() {
            continue;
        }
        if value.is_empty() || path.starts_with(value) {
            decision = Some(key == "allow" || value.is_empty());
        }
    }
    decision.unwrap_or(true)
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

    #[test]
    fn robots_txt_disallow_wins_for_the_named_agent() {
        let robots =
            "User-agent: *\nDisallow: /private\n\nUser-agent: eurepraxis\nDisallow: /secret\n";
        assert!(!robots_allows(robots, "/secret/a", "eurepraxis"));
        assert!(robots_allows(robots, "/public", "eurepraxis"));
        assert!(!robots_allows(robots, "/private/a", "other"));
    }
}
