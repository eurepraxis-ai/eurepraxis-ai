//! PubMed adapter, over NCBI E-utilities.
//!
//! Two calls: ESearch maps a reference to PMIDs, ESummary returns metadata.
//! PubMed is authoritative for the PMID and for biomedical coverage, but its
//! summary records carry abbreviated author names and no abstract — Crossref is
//! the complement. Neither provider alone produces a complete `Paper`, which is
//! exactly why `merge` exists.
//!
//! Rate limits: 3 requests/second unauthenticated, 10 with `NCBI_API_KEY`.

use chrono::Utc;
use eurepraxis_core::model::{Author, Paper, Publication, Source, SourceKind};
use eurepraxis_core::{Error, Result};
use serde::Deserialize;

use crate::reference::Reference;

const DEFAULT_BASE: &str = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils";

pub struct PubMedAdapter {
    http: reqwest::Client,
    base_url: String,
    api_key: Option<String>,
}

impl PubMedAdapter {
    pub fn new(http: reqwest::Client) -> Self {
        Self {
            http,
            base_url: DEFAULT_BASE.to_string(),
            api_key: std::env::var("NCBI_API_KEY").ok().filter(|s| !s.is_empty()),
        }
    }

    pub fn with_base_url(mut self, base_url: impl Into<String>) -> Self {
        self.base_url = base_url.into();
        self
    }

    pub fn name(&self) -> &'static str {
        "pubmed"
    }

    pub async fn resolve(&self, reference: &Reference) -> Result<Option<Paper>> {
        let pmid = match reference {
            Reference::Pmid(pmid) => pmid.clone(),
            other => match self.search_pmid(other).await? {
                Some(pmid) => pmid,
                None => return Ok(None),
            },
        };

        let body = self
            .get(
                "esummary.fcgi",
                &[("db", "pubmed"), ("id", &pmid), ("retmode", "json")],
            )
            .await?;

        parse_summary(&body, &pmid)
    }

    /// ESearch: reference -> best matching PMID.
    ///
    /// Two passes, because ESearch's defaults are actively misleading for this
    /// use. Unqualified terms are expanded across All Fields and returned
    /// newest-first, so taking the first result of a naive title search yields
    /// the most *recent* loose match rather than the paper asked for. The first
    /// pass therefore pins the phrase to the `[Title]` field; only if that finds
    /// nothing does it fall back to a relevance-sorted search.
    async fn search_pmid(&self, reference: &Reference) -> Result<Option<String>> {
        // A DOI is an exact identifier, so it is searched as one. Wrapping it in
        // a title search would always miss and burn a request against the rate
        // limit before the fallback rescued it.
        if let Some(doi) = reference.as_doi() {
            return self.search_once(&doi_term(doi), "relevance").await;
        }

        if let Some(pmid) = self
            .search_once(&title_term(reference.term()), "relevance")
            .await?
        {
            return Ok(Some(pmid));
        }

        self.search_once(reference.term(), "relevance").await
    }

    async fn search_once(&self, term: &str, sort: &str) -> Result<Option<String>> {
        let body = self
            .get(
                "esearch.fcgi",
                &[
                    ("db", "pubmed"),
                    ("term", term),
                    ("sort", sort),
                    ("retmode", "json"),
                    ("retmax", "1"),
                ],
            )
            .await?;

        parse_search(&body)
    }

    async fn get(&self, endpoint: &str, params: &[(&str, &str)]) -> Result<String> {
        let mut query: Vec<(&str, &str)> = params.to_vec();
        if let Some(key) = &self.api_key {
            query.push(("api_key", key));
        }

        let response = self
            .http
            .get(format!("{}/{}", self.base_url, endpoint))
            .query(&query)
            .send()
            .await
            .map_err(|e| Error::Provider(format!("pubmed: {e}")))?;

        if !response.status().is_success() {
            return Err(Error::Provider(format!(
                "pubmed: HTTP {}",
                response.status()
            )));
        }

        response
            .text()
            .await
            .map_err(|e| Error::Provider(format!("pubmed: {e}")))
    }
}

/// Parse an ESearch response, returning the first PMID if there is one.
pub fn parse_search(body: &str) -> Result<Option<String>> {
    #[derive(Deserialize)]
    struct Envelope {
        esearchresult: SearchResult,
    }
    #[derive(Deserialize)]
    struct SearchResult {
        #[serde(default)]
        idlist: Vec<String>,
    }

    let envelope: Envelope =
        serde_json::from_str(body).map_err(|e| Error::Provider(format!("pubmed: {e}")))?;
    Ok(envelope.esearchresult.idlist.into_iter().next())
}

/// Parse an ESummary response into the normalized schema.
///
/// Kept separate from the HTTP call so it can be tested against recorded
/// fixtures rather than a live API.
pub fn parse_summary(body: &str, pmid: &str) -> Result<Option<Paper>> {
    let envelope: SummaryEnvelope =
        serde_json::from_str(body).map_err(|e| Error::Provider(format!("pubmed: {e}")))?;

    // The `result` object mixes a `uids` array in with the records themselves,
    // so records are pulled out by key rather than deserialized wholesale.
    let Some(raw) = envelope.result.get(pmid) else {
        return Ok(None);
    };

    let record: Record =
        serde_json::from_value(raw.clone()).map_err(|e| Error::Provider(format!("pubmed: {e}")))?;

    Ok(Some(record.to_paper(pmid)))
}

#[derive(Deserialize)]
struct SummaryEnvelope {
    result: std::collections::HashMap<String, serde_json::Value>,
}

#[derive(Deserialize)]
struct Record {
    #[serde(default)]
    title: String,
    #[serde(default)]
    source: Option<String>,
    #[serde(default)]
    pubdate: Option<String>,
    #[serde(default)]
    issn: Option<String>,
    #[serde(default)]
    authors: Vec<SummaryAuthor>,
    #[serde(default)]
    articleids: Vec<ArticleId>,
}

#[derive(Deserialize)]
struct SummaryAuthor {
    #[serde(default)]
    name: String,
    #[serde(default)]
    authtype: Option<String>,
}

#[derive(Deserialize)]
struct ArticleId {
    idtype: String,
    value: String,
}

impl Record {
    fn to_paper(&self, pmid: &str) -> Paper {
        let doi = self
            .articleids
            .iter()
            .find(|id| id.idtype == "doi")
            .map(|id| id.value.clone());

        let publication = self.source.clone().map(|venue| Publication {
            id: Default::default(),
            venue,
            year: self.pubdate.as_deref().and_then(parse_year),
            issn: self.issn.clone(),
        });

        let authors = self
            .authors
            .iter()
            .filter(|a| a.authtype.as_deref() != Some("CollectiveName"))
            .map(|a| Author {
                id: Default::default(),
                full_name: a.name.clone(),
                affiliations: Vec::new(),
                orcid: None,
            })
            .collect();

        Paper {
            id: Default::default(),
            // ESummary titles carry a trailing period that is not part of the title.
            title: self.title.trim_end_matches('.').to_string(),
            abstract_text: None,
            doi,
            authors,
            publication,
            sources: self.source_records(pmid),
        }
    }
}

impl Record {
    /// Every identifier this record carries, as provenance.
    ///
    /// The PMC id matters beyond provenance: it is what makes open-access full
    /// text retrievable later, so dropping it would cost the pipeline a source
    /// of full text it already had in hand.
    fn source_records(&self, pmid: &str) -> Vec<Source> {
        let mut sources = vec![Source {
            id: Default::default(),
            kind: SourceKind::PubMed,
            external_id: format!("PMID:{pmid}"),
            retrieved_at: Utc::now(),
        }];

        if let Some(pmcid) = self
            .articleids
            .iter()
            .find(|id| id.idtype == "pmc")
            .map(|id| id.value.clone())
        {
            sources.push(Source {
                id: Default::default(),
                kind: SourceKind::Pmc,
                external_id: pmcid,
                retrieved_at: Utc::now(),
            });
        }

        sources
    }
}

/// Pin a search phrase to the `[Title]` field, so a title lookup cannot drift
/// into an All-Fields match on an unrelated paper.
fn title_term(term: &str) -> String {
    format!("\"{}\"[Title]", term.replace('"', ""))
}

/// Search a DOI as the identifier it is, via PubMed's Article Identifier field.
fn doi_term(doi: &str) -> String {
    format!("\"{}\"[AID]", doi.replace('"', ""))
}

/// PubMed dates are free text: "2020 Sep 16", "2020 Sep", "2020".
fn parse_year(pubdate: &str) -> Option<i32> {
    pubdate.split_whitespace().next()?.parse().ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    const SEARCH: &str = include_str!("../../tests/fixtures/pubmed_esearch.json");
    const SUMMARY: &str = include_str!("../../tests/fixtures/pubmed_esummary.json");

    #[test]
    fn extracts_the_first_pmid_from_a_search() {
        assert_eq!(parse_search(SEARCH).unwrap().as_deref(), Some("32939066"));
    }

    #[test]
    fn an_empty_search_resolves_to_nothing() {
        let empty = r#"{"esearchresult":{"count":"0","idlist":[]}}"#;
        assert_eq!(parse_search(empty).unwrap(), None);
    }

    #[test]
    fn parses_a_recorded_summary() {
        let paper = parse_summary(SUMMARY, "32939066").unwrap().unwrap();

        assert_eq!(paper.title, "Array programming with NumPy");
        assert_eq!(paper.doi.as_deref(), Some("10.1038/s41586-020-2649-2"));
        assert_eq!(paper.publication.as_ref().unwrap().venue, "Nature");
        assert_eq!(paper.publication.as_ref().unwrap().year, Some(2020));
        assert_eq!(paper.sources[0].external_id, "PMID:32939066");
    }

    #[test]
    fn summaries_carry_no_abstract_which_is_why_merge_exists() {
        let paper = parse_summary(SUMMARY, "32939066").unwrap().unwrap();
        assert!(paper.abstract_text.is_none());
    }

    #[test]
    fn drops_collective_author_entries() {
        let paper = parse_summary(SUMMARY, "32939066").unwrap().unwrap();

        assert_eq!(paper.authors.len(), 2);
        assert_eq!(paper.authors[0].full_name, "Harris CR");
    }

    #[test]
    fn the_pmc_id_is_captured_because_it_unlocks_full_text() {
        let paper = parse_summary(SUMMARY, "32939066").unwrap().unwrap();

        let pmc: Vec<&str> = paper
            .sources
            .iter()
            .filter(|s| s.kind == SourceKind::Pmc)
            .map(|s| s.external_id.as_str())
            .collect();
        assert_eq!(pmc, vec!["PMC7759461"]);
    }

    #[test]
    fn a_missing_record_resolves_to_nothing() {
        assert!(parse_summary(SUMMARY, "99999999").unwrap().is_none());
    }

    #[test]
    fn title_searches_are_pinned_to_the_title_field() {
        // Without this, ESearch expands the phrase across All Fields and
        // returns newest-first, which confidently yields the wrong paper.
        assert_eq!(
            title_term("Array programming with NumPy"),
            "\"Array programming with NumPy\"[Title]"
        );
    }

    #[test]
    fn dois_are_searched_as_identifiers_not_titles() {
        assert_eq!(
            doi_term("10.1038/s41586-020-2649-2"),
            "\"10.1038/s41586-020-2649-2\"[AID]"
        );
    }

    #[test]
    fn title_terms_cannot_break_out_of_their_quoting() {
        assert_eq!(title_term(r#"a "b" c"#), "\"a b c\"[Title]");
    }

    #[test]
    fn parses_years_from_free_text_dates() {
        assert_eq!(parse_year("2020 Sep 16"), Some(2020));
        assert_eq!(parse_year("2020"), Some(2020));
        assert_eq!(parse_year(""), None);
    }
}
