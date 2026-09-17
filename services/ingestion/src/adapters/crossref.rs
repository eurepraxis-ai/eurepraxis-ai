//! Crossref adapter.
//!
//! Crossref is authoritative for DOIs, venue and author lists, and is the
//! broadest source by coverage. It frequently lacks an abstract, and when it
//! has one it is JATS-tagged rather than plain text. PubMed is the complement.

use chrono::Utc;
use eurepraxis_core::model::{Author, Paper, Publication, Source, SourceKind};
use eurepraxis_core::{Error, Result};
use serde::Deserialize;

use crate::reference::Reference;

const DEFAULT_BASE: &str = "https://api.crossref.org";

pub struct CrossrefAdapter {
    http: reqwest::Client,
    base_url: String,
    /// Crossref's "polite pool" is markedly faster and is requested by
    /// supplying a contact address.
    mailto: Option<String>,
}

impl CrossrefAdapter {
    pub fn new(http: reqwest::Client) -> Self {
        Self {
            http,
            base_url: DEFAULT_BASE.to_string(),
            mailto: std::env::var("CROSSREF_MAILTO")
                .ok()
                .filter(|s| !s.is_empty()),
        }
    }

    pub fn with_base_url(mut self, base_url: impl Into<String>) -> Self {
        self.base_url = base_url.into();
        self
    }

    pub fn name(&self) -> &'static str {
        "crossref"
    }

    /// Crossref can only resolve a DOI directly; anything else is not its job.
    pub async fn resolve(&self, reference: &Reference) -> Result<Option<Paper>> {
        let Some(doi) = reference.as_doi() else {
            return Ok(None);
        };

        let mut url = format!("{}/works/{}", self.base_url, doi);
        if let Some(mailto) = &self.mailto {
            url.push_str(&format!("?mailto={mailto}"));
        }

        let response = self
            .http
            .get(&url)
            .send()
            .await
            .map_err(|e| Error::Provider(format!("crossref: {e}")))?;

        if response.status() == reqwest::StatusCode::NOT_FOUND {
            return Ok(None);
        }
        if !response.status().is_success() {
            return Err(Error::Provider(format!(
                "crossref: HTTP {}",
                response.status()
            )));
        }

        let body = response
            .text()
            .await
            .map_err(|e| Error::Provider(format!("crossref: {e}")))?;

        parse_work(&body).map(Some)
    }
}

/// Parse a Crossref `/works/{doi}` response into the normalized schema.
///
/// Kept separate from the HTTP call so it can be tested against recorded
/// fixtures rather than a live API.
pub fn parse_work(body: &str) -> Result<Paper> {
    let envelope: Envelope =
        serde_json::from_str(body).map_err(|e| Error::Provider(format!("crossref: {e}")))?;
    Ok(envelope.message.into_paper())
}

#[derive(Deserialize)]
struct Envelope {
    message: Work,
}

#[derive(Deserialize)]
struct Work {
    #[serde(rename = "DOI")]
    doi: Option<String>,
    #[serde(default)]
    title: Vec<String>,
    #[serde(default)]
    author: Vec<CrossrefAuthor>,
    #[serde(rename = "container-title", default)]
    container_title: Vec<String>,
    #[serde(rename = "ISSN", default)]
    issn: Vec<String>,
    #[serde(default)]
    issued: Option<DateParts>,
    #[serde(rename = "abstract", default)]
    abstract_text: Option<String>,
}

#[derive(Deserialize)]
struct CrossrefAuthor {
    given: Option<String>,
    family: Option<String>,
    name: Option<String>,
    #[serde(rename = "ORCID")]
    orcid: Option<String>,
    #[serde(default)]
    affiliation: Vec<Affiliation>,
}

#[derive(Deserialize)]
struct Affiliation {
    name: Option<String>,
}

#[derive(Deserialize)]
struct DateParts {
    #[serde(rename = "date-parts", default)]
    date_parts: Vec<Vec<i32>>,
}

impl DateParts {
    fn year(&self) -> Option<i32> {
        self.date_parts.first()?.first().copied()
    }
}

impl Work {
    fn into_paper(self) -> Paper {
        let year = self.issued.as_ref().and_then(DateParts::year);

        let publication = self
            .container_title
            .into_iter()
            .next()
            .map(|venue| Publication {
                id: Default::default(),
                venue,
                year,
                issn: self.issn.into_iter().next(),
            });

        let authors = self
            .author
            .into_iter()
            .map(|a| Author {
                id: Default::default(),
                full_name: a.display_name(),
                affiliations: a.affiliation.into_iter().filter_map(|x| x.name).collect(),
                orcid: a
                    .orcid
                    .map(|o| o.rsplit('/').next().unwrap_or(o.as_str()).to_string()),
            })
            .collect();

        let source = Source {
            id: Default::default(),
            kind: SourceKind::Crossref,
            external_id: self
                .doi
                .clone()
                .map(|d| format!("doi:{d}"))
                .unwrap_or_else(|| "crossref:unknown".to_string()),
            retrieved_at: Utc::now(),
        };

        Paper {
            id: Default::default(),
            // Publisher titles carry typesetting markup — "<scp>RNA</scp>" for
            // small caps — and line breaks from the source record. Stored raw,
            // they surface in every claim and report drawn from the paper.
            title: self
                .title
                .into_iter()
                .next()
                .map(|t| strip_jats(&t))
                .unwrap_or_default(),
            abstract_text: self.abstract_text.map(|a| strip_jats(&a)),
            doi: self.doi,
            authors,
            publication,
            sources: vec![source],
        }
    }
}

impl CrossrefAuthor {
    fn display_name(&self) -> String {
        match (&self.given, &self.family) {
            (Some(given), Some(family)) => format!("{given} {family}"),
            (None, Some(family)) => family.clone(),
            (Some(given), None) => given.clone(),
            (None, None) => self.name.clone().unwrap_or_default(),
        }
    }
}

/// Crossref abstracts arrive as JATS XML. Strip the tags rather than storing
/// markup that would later leak into passages and claims.
///
/// `<jats:title>` content is dropped rather than kept: it holds the section
/// heading ("Abstract"), which is not part of the abstract and would otherwise
/// contaminate every passage and claim derived from it.
pub fn strip_jats(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut chars = input.chars().peekable();
    let mut suppress_depth = 0usize;

    while let Some(ch) = chars.next() {
        if ch != '<' {
            if suppress_depth == 0 {
                out.push(ch);
            }
            continue;
        }

        // Consume the tag and note whether it opens or closes a title element.
        let mut tag = String::new();
        for c in chars.by_ref() {
            if c == '>' {
                break;
            }
            tag.push(c);
        }

        let closing = tag.starts_with('/');
        let name = tag
            .trim_start_matches('/')
            .split([' ', '\t', '\n'])
            .next()
            .unwrap_or("")
            .rsplit(':')
            .next()
            .unwrap_or("");

        if name == "title" && !tag.ends_with('/') {
            if closing {
                suppress_depth = suppress_depth.saturating_sub(1);
            } else {
                suppress_depth += 1;
            }
        }
    }

    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    const FIXTURE: &str = include_str!("../../tests/fixtures/crossref_work.json");

    #[test]
    fn parses_a_recorded_work() {
        let paper = parse_work(FIXTURE).unwrap();

        assert_eq!(paper.doi.as_deref(), Some("10.1038/s41586-020-2649-2"));
        assert_eq!(paper.title, "Array programming with NumPy");
        assert_eq!(paper.publication.as_ref().unwrap().venue, "Nature");
        assert_eq!(paper.publication.as_ref().unwrap().year, Some(2020));
        assert_eq!(paper.sources[0].kind, SourceKind::Crossref);
    }

    #[test]
    fn builds_author_names_and_bare_orcids() {
        let paper = parse_work(FIXTURE).unwrap();

        assert_eq!(paper.authors[0].full_name, "Charles R. Harris");
        assert_eq!(
            paper.authors[1].orcid.as_deref(),
            Some("0000-0002-6001-1187")
        );
        assert_eq!(
            paper.authors[1].affiliations,
            vec!["Quansight, Austin, TX, USA"]
        );
    }

    #[test]
    fn strips_jats_markup_from_abstracts() {
        let paper = parse_work(FIXTURE).unwrap();

        let abstract_text = paper.abstract_text.unwrap();
        assert!(!abstract_text.contains('<'));
        assert!(abstract_text.starts_with("Array programming provides"));
    }

    #[test]
    fn typesetting_markup_is_stripped_from_titles() {
        // Seen in the wild: "Interplay between\n<scp>RNA</scp>" reached a
        // report with the tags intact.
        assert_eq!(
            strip_jats("Interplay between\n      <scp>RNA</scp>\n   modification"),
            "Interplay between RNA modification"
        );
    }

    #[test]
    fn strip_jats_collapses_whitespace() {
        assert_eq!(strip_jats("<jats:p>a\n  b</jats:p>"), "a b");
    }

    #[test]
    fn strip_jats_drops_section_headings() {
        // "Abstract" is a JATS heading, not abstract text; keeping it would
        // contaminate every passage derived from this record.
        assert_eq!(
            strip_jats("<jats:title>Abstract</jats:title><jats:p>Real text.</jats:p>"),
            "Real text."
        );
    }

    #[test]
    fn strip_jats_handles_attributes_and_self_closing_tags() {
        assert_eq!(
            strip_jats(r#"<jats:p id="p1">a<jats:break/>b</jats:p>"#),
            "ab"
        );
    }
}
