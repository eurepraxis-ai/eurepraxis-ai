//! DataCite adapter.
//!
//! Crossref does not hold DataCite DOIs, so without this every arXiv, Zenodo
//! and figshare reference fails to resolve at all — and a preprint that cannot
//! be resolved cannot have its full text retrieved either.

use chrono::Utc;
use eurepraxis_core::model::{Author, Paper, Publication, Source, SourceKind};
use eurepraxis_core::{Error, Result};
use serde::Deserialize;

use crate::reference::Reference;

const DEFAULT_BASE: &str = "https://api.datacite.org";

pub struct DataCiteAdapter {
    http: reqwest::Client,
    base_url: String,
}

impl DataCiteAdapter {
    pub fn new(http: reqwest::Client) -> Self {
        Self {
            http,
            base_url: DEFAULT_BASE.to_string(),
        }
    }

    pub fn with_base_url(mut self, base_url: impl Into<String>) -> Self {
        self.base_url = base_url.into();
        self
    }

    pub fn name(&self) -> &'static str {
        "datacite"
    }

    pub async fn resolve(&self, reference: &Reference) -> Result<Option<Paper>> {
        let Some(doi) = reference.as_doi() else {
            return Ok(None);
        };

        let url = format!("{}/dois/{}", self.base_url, doi);
        let response = self
            .http
            .get(&url)
            .send()
            .await
            .map_err(|e| Error::Provider(format!("datacite: {e}")))?;

        if response.status() == reqwest::StatusCode::NOT_FOUND {
            return Ok(None);
        }
        if !response.status().is_success() {
            return Err(Error::Provider(format!(
                "datacite: HTTP {}",
                response.status()
            )));
        }

        let body = response
            .text()
            .await
            .map_err(|e| Error::Provider(format!("datacite: {e}")))?;

        parse_doi(&body).map(Some)
    }
}

/// Parse a DataCite `/dois/{doi}` response into the normalized schema.
pub fn parse_doi(body: &str) -> Result<Paper> {
    let envelope: Envelope =
        serde_json::from_str(body).map_err(|e| Error::Provider(format!("datacite: {e}")))?;
    Ok(envelope.data.attributes.into_paper())
}

#[derive(Deserialize)]
struct Envelope {
    data: Data,
}

#[derive(Deserialize)]
struct Data {
    attributes: Attributes,
}

#[derive(Deserialize)]
struct Attributes {
    doi: Option<String>,
    #[serde(default)]
    titles: Vec<Title>,
    #[serde(default)]
    creators: Vec<Creator>,
    #[serde(default)]
    descriptions: Vec<Description>,
    publisher: Option<String>,
    #[serde(rename = "publicationYear")]
    publication_year: Option<i32>,
}

#[derive(Deserialize)]
struct Title {
    title: Option<String>,
}

#[derive(Deserialize)]
struct Creator {
    name: Option<String>,
    #[serde(rename = "givenName")]
    given_name: Option<String>,
    #[serde(rename = "familyName")]
    family_name: Option<String>,
    #[serde(default)]
    affiliation: Vec<serde_json::Value>,
}

#[derive(Deserialize)]
struct Description {
    description: Option<String>,
    #[serde(rename = "descriptionType")]
    description_type: Option<String>,
}

impl Attributes {
    fn into_paper(self) -> Paper {
        let publisher = self.publisher.clone();

        let publication = publisher.clone().map(|venue| Publication {
            id: Default::default(),
            venue,
            year: self.publication_year,
            issn: None,
        });

        let authors = self
            .creators
            .into_iter()
            .map(|c| Author {
                id: Default::default(),
                full_name: c.display_name(),
                affiliations: c
                    .affiliation
                    .into_iter()
                    .filter_map(|a| match a {
                        serde_json::Value::String(s) => Some(s),
                        serde_json::Value::Object(o) => {
                            o.get("name").and_then(|n| n.as_str()).map(str::to_string)
                        }
                        _ => None,
                    })
                    .collect(),
                orcid: None,
            })
            .collect();

        let abstract_text = self
            .descriptions
            .into_iter()
            .find(|d| d.description_type.as_deref() == Some("Abstract"))
            .and_then(|d| d.description);

        Paper {
            id: Default::default(),
            title: self
                .titles
                .into_iter()
                .find_map(|t| t.title)
                .map(|t| crate::adapters::crossref::strip_jats(&t))
                .unwrap_or_default(),
            abstract_text,
            doi: self.doi.clone(),
            authors,
            publication,
            sources: source_records(self.doi.as_deref(), publisher.as_deref()),
        }
    }
}

/// Record an arXiv source when DataCite says arXiv published it.
///
/// This is not cosmetic: full-text retrieval looks for exactly this source to
/// know it can fetch the PDF from arXiv.
fn source_records(doi: Option<&str>, publisher: Option<&str>) -> Vec<Source> {
    let Some(doi) = doi else {
        return Vec::new();
    };

    let mut sources = vec![Source {
        id: Default::default(),
        kind: SourceKind::DataCite,
        external_id: format!("doi:{doi}"),
        retrieved_at: Utc::now(),
    }];

    let lowered = doi.to_ascii_lowercase();
    if let Some(arxiv_id) = lowered.strip_prefix("10.48550/arxiv.") {
        if publisher.is_some_and(|p| p.eq_ignore_ascii_case("arXiv")) {
            sources.push(Source {
                id: Default::default(),
                kind: SourceKind::Arxiv,
                external_id: format!("arXiv:{arxiv_id}"),
                retrieved_at: Utc::now(),
            });
        }
    }

    sources
}

impl Creator {
    /// DataCite names arrive as "Family, Given"; readers expect "Given Family".
    fn display_name(&self) -> String {
        match (&self.given_name, &self.family_name) {
            (Some(given), Some(family)) => format!("{given} {family}"),
            _ => match &self.name {
                Some(name) => match name.split_once(", ") {
                    Some((family, given)) => format!("{given} {family}"),
                    None => name.clone(),
                },
                None => String::new(),
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const FIXTURE: &str = include_str!("../../tests/fixtures/datacite_doi.json");

    #[test]
    fn parses_a_recorded_arxiv_record() {
        let paper = parse_doi(FIXTURE).unwrap();

        assert_eq!(paper.title, "Attention Is All You Need");
        assert_eq!(paper.publication.as_ref().unwrap().venue, "arXiv");
        assert_eq!(paper.publication.as_ref().unwrap().year, Some(2017));
        assert!(
            paper
                .abstract_text
                .unwrap()
                .starts_with("The dominant sequence")
        );
    }

    #[test]
    fn reorders_family_first_names() {
        let paper = parse_doi(FIXTURE).unwrap();

        assert_eq!(paper.authors[0].full_name, "Ashish Vaswani");
        assert_eq!(paper.authors[1].full_name, "Noam Shazeer");
    }

    #[test]
    fn records_an_arxiv_source_so_the_pdf_can_be_found() {
        let paper = parse_doi(FIXTURE).unwrap();

        let arxiv: Vec<&str> = paper
            .sources
            .iter()
            .filter(|s| s.kind == SourceKind::Arxiv)
            .map(|s| s.external_id.as_str())
            .collect();
        assert_eq!(arxiv, vec!["arXiv:1706.03762"]);
    }

    #[test]
    fn a_non_arxiv_datacite_doi_records_no_arxiv_source() {
        let sources = source_records(Some("10.5281/zenodo.1234567"), Some("Zenodo"));

        assert_eq!(sources.len(), 1);
        assert_eq!(sources[0].kind, SourceKind::DataCite);
    }
}
