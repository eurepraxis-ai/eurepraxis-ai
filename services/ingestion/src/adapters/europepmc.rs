//! Europe PMC search.
//!
//! The other adapters resolve one known reference. This one answers a question:
//! it is how a corpus on a topic comes into existence, and a corpus is what
//! anything above a single claim — contradictions, findings, gaps — requires.
//!
//! Results are restricted to papers whose full text Europe PMC actually holds.
//! A search that returns records the pipeline cannot then read is worse than a
//! smaller one that it can.

use chrono::Utc;
use eurepraxis_core::model::{Author, Paper, Publication, Source, SourceKind};
use eurepraxis_core::{Error, Result};
use serde::Deserialize;

const DEFAULT_BASE: &str = "https://www.ebi.ac.uk/europepmc/webservices/rest";

pub struct EuropePmcAdapter {
    http: reqwest::Client,
    base_url: String,
}

impl EuropePmcAdapter {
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
        "europepmc"
    }

    /// Search for open-access papers whose full text can be retrieved.
    pub async fn search(&self, query: &str, limit: usize) -> Result<Vec<Paper>> {
        let response = self
            .http
            .get(format!("{}/search", self.base_url))
            .query(&[
                ("query", open_access_query(query).as_str()),
                ("format", "json"),
                ("resultType", "core"),
                ("pageSize", &limit.min(1000).to_string()),
            ])
            .send()
            .await
            .map_err(|e| Error::Provider(format!("europepmc: {e}")))?;

        if !response.status().is_success() {
            return Err(Error::Provider(format!(
                "europepmc: HTTP {}",
                response.status()
            )));
        }

        let body = response
            .text()
            .await
            .map_err(|e| Error::Provider(format!("europepmc: {e}")))?;

        parse_search(&body)
    }
}

/// Restrict a query to papers Europe PMC holds the full text for.
///
/// `OPEN_ACCESS:y` alone still returns records whose text lives elsewhere;
/// `IN_EPMC:y` is what guarantees the pipeline can read what it finds.
pub fn open_access_query(query: &str) -> String {
    format!("({query}) AND OPEN_ACCESS:y AND IN_EPMC:y")
}

/// Parse a Europe PMC search response into normalized papers.
pub fn parse_search(body: &str) -> Result<Vec<Paper>> {
    let envelope: Envelope =
        serde_json::from_str(body).map_err(|e| Error::Provider(format!("europepmc: {e}")))?;

    Ok(envelope
        .result_list
        .result
        .into_iter()
        .map(Record::into_paper)
        .collect())
}

#[derive(Deserialize)]
struct Envelope {
    #[serde(rename = "resultList")]
    result_list: ResultList,
}

#[derive(Deserialize)]
struct ResultList {
    #[serde(default)]
    result: Vec<Record>,
}

#[derive(Deserialize)]
struct Record {
    #[serde(default)]
    title: String,
    doi: Option<String>,
    pmid: Option<String>,
    pmcid: Option<String>,
    #[serde(rename = "abstractText")]
    abstract_text: Option<String>,
    #[serde(rename = "journalTitle")]
    journal_title: Option<String>,
    // The journal is usually nested here rather than at the top level, so
    // reading only `journalTitle` loses the venue and the year with it.
    #[serde(rename = "journalInfo", default)]
    journal_info: Option<JournalInfo>,
    #[serde(rename = "pubYear")]
    pub_year: Option<String>,
    #[serde(rename = "authorList", default)]
    author_list: Option<AuthorList>,
}

#[derive(Deserialize)]
struct JournalInfo {
    #[serde(rename = "yearOfPublication")]
    year_of_publication: Option<i32>,
    journal: Option<Journal>,
}

#[derive(Deserialize)]
struct Journal {
    title: Option<String>,
    issn: Option<String>,
}

#[derive(Deserialize)]
struct AuthorList {
    #[serde(default)]
    author: Vec<SearchAuthor>,
}

#[derive(Deserialize)]
struct SearchAuthor {
    #[serde(rename = "fullName")]
    full_name: Option<String>,
}

impl Record {
    fn into_paper(mut self) -> Paper {
        // Built before the record is consumed, since it reads the identifiers.
        let sources = self.source_records();
        let abstract_text = self.abstract_text.take();
        let authors = self.author_list.take();

        let info = self.journal_info.take();
        let journal = info.as_ref().and_then(|i| i.journal.as_ref());

        let venue = journal
            .and_then(|j| j.title.clone())
            .or_else(|| self.journal_title.clone());
        let year = info
            .as_ref()
            .and_then(|i| i.year_of_publication)
            .or_else(|| self.pub_year.as_deref().and_then(|y| y.parse().ok()));

        let publication = venue.map(|venue| Publication {
            id: Default::default(),
            venue,
            year,
            issn: journal.and_then(|j| j.issn.clone()),
        });

        let authors = authors
            .map(|list| {
                list.author
                    .into_iter()
                    .filter_map(|a| a.full_name)
                    .map(|full_name| Author {
                        id: Default::default(),
                        full_name,
                        affiliations: Vec::new(),
                        orcid: None,
                    })
                    .collect()
            })
            .unwrap_or_default();

        Paper {
            id: Default::default(),
            title: clean_markup(&self.title),
            abstract_text: abstract_text.as_deref().map(clean_markup),
            doi: self.doi,
            authors,
            publication,
            sources,
        }
    }

    /// Every identifier the record carries. The PMC id is the one that matters
    /// operationally: it is what full-text retrieval needs.
    fn source_records(&self) -> Vec<Source> {
        let mut sources = Vec::new();
        let now = Utc::now();

        if let Some(pmcid) = &self.pmcid {
            sources.push(Source {
                id: Default::default(),
                kind: SourceKind::Pmc,
                external_id: pmcid.clone(),
                retrieved_at: now,
            });
        }
        if let Some(pmid) = &self.pmid {
            sources.push(Source {
                id: Default::default(),
                kind: SourceKind::PubMed,
                external_id: format!("PMID:{pmid}"),
                retrieved_at: now,
            });
        }
        if let Some(doi) = &self.doi {
            sources.push(Source {
                id: Default::default(),
                kind: SourceKind::Crossref,
                external_id: format!("doi:{doi}"),
                retrieved_at: now,
            });
        }

        sources
    }
}

/// Strip the markup Europe PMC embeds in titles and abstracts.
///
/// Titles arrive containing escaped tags — `&lt;i&gt;` — which would otherwise
/// be stored verbatim and surface in every report and claim drawn from them.
pub fn clean_markup(input: &str) -> String {
    let decoded = input
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&apos;", "'")
        .replace("&#x2019;", "\u{2019}")
        .replace("&nbsp;", " ")
        // Ampersand last, so a doubly-escaped entity is not resurrected into a
        // tag by an earlier replacement.
        .replace("&amp;", "&");

    let mut out = String::with_capacity(decoded.len());
    let mut depth = 0usize;
    for ch in decoded.chars() {
        match ch {
            '<' => depth += 1,
            '>' => depth = depth.saturating_sub(1),
            c if depth == 0 => out.push(c),
            _ => {}
        }
    }

    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    const FIXTURE: &str = include_str!("../../tests/fixtures/europepmc_search.json");

    #[test]
    fn a_query_is_restricted_to_retrievable_full_text() {
        // OPEN_ACCESS alone still returns records whose text lives elsewhere.
        let query = open_access_query("sickle cell AND hydroxyurea");

        assert!(query.contains("IN_EPMC:y"));
        assert!(query.contains("OPEN_ACCESS:y"));
        assert!(query.starts_with("(sickle cell AND hydroxyurea)"));
    }

    #[test]
    fn parses_recorded_search_results() {
        let papers = parse_search(FIXTURE).unwrap();

        assert_eq!(papers.len(), 2);
        assert_eq!(papers[0].title, "Hydroxyurea for sickle cell disease");
        assert_eq!(papers[0].publication.as_ref().unwrap().year, Some(2024));
        assert_eq!(papers[0].authors[0].full_name, "Adekile A");
    }

    #[test]
    fn the_pmc_id_is_recorded_because_retrieval_needs_it() {
        let papers = parse_search(FIXTURE).unwrap();

        let pmc: Vec<&str> = papers[0]
            .sources
            .iter()
            .filter(|s| s.kind == SourceKind::Pmc)
            .map(|s| s.external_id.as_str())
            .collect();
        assert_eq!(pmc, vec!["PMC11111111"]);
    }

    #[test]
    fn a_record_missing_optional_fields_still_parses() {
        let papers = parse_search(FIXTURE).unwrap();

        assert!(papers[1].doi.is_none());
        assert!(papers[1].authors.is_empty());
        assert!(papers[1].publication.is_none());
    }

    #[test]
    fn escaped_markup_is_stripped_from_titles() {
        // Otherwise "&lt;i&gt;" is stored verbatim and reappears in every
        // report and claim drawn from the paper.
        assert_eq!(
            clean_markup("Severity: &lt;i&gt;A Data-Driven Insight&lt;/i&gt;."),
            "Severity: A Data-Driven Insight."
        );
    }

    #[test]
    fn a_doubly_escaped_ampersand_does_not_become_a_tag() {
        assert_eq!(clean_markup("Smith &amp;amp; Jones"), "Smith &amp; Jones");
    }

    #[test]
    fn the_venue_and_year_come_from_the_nested_journal_record() {
        // They are not at the top level, and reading only journalTitle loses
        // the venue and the year with it.
        let papers = parse_search(FIXTURE).unwrap();
        let publication = papers[0].publication.as_ref().unwrap();

        assert_eq!(publication.venue, "Blood advances");
        assert_eq!(publication.year, Some(2024));
        assert_eq!(publication.issn.as_deref(), Some("2473-9529"));
    }

    #[test]
    fn an_empty_result_list_is_not_an_error() {
        assert_eq!(
            parse_search(r#"{"resultList":{"result":[]}}"#)
                .unwrap()
                .len(),
            0
        );
    }
}
