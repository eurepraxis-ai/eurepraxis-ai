//! Full-text retrieval.
//!
//! Resolution gives metadata; this gives the document the evidence chain is
//! ultimately anchored in. Sources are tried in order of how much structure
//! they return, because structure is what survives into provenance.

use eurepraxis_core::model::{Paper, SourceKind};
use eurepraxis_core::{ContentHash, Error, Result};

const EUROPE_PMC: &str = "https://www.ebi.ac.uk/europepmc/webservices/rest";
const ARXIV: &str = "https://arxiv.org/pdf";

/// A retrieved document, before it is stored.
#[derive(Debug, Clone)]
pub struct FullText {
    pub bytes: Vec<u8>,
    pub media_type: String,
    pub retrieved_from: String,
    pub content_hash: ContentHash,
}

impl FullText {
    fn new(bytes: Vec<u8>, media_type: &str, retrieved_from: String) -> Self {
        Self {
            content_hash: ContentHash::of(&bytes),
            bytes,
            media_type: media_type.to_string(),
            retrieved_from,
        }
    }

    /// The object-storage key, derived from the content hash so that the same
    /// document retrieved twice occupies one object.
    pub fn storage_key(&self) -> String {
        let extension = if self.media_type.contains("pdf") {
            "pdf"
        } else {
            "xml"
        };
        format!("documents/{}.{extension}", self.content_hash)
    }
}

pub struct FullTextRetriever {
    http: reqwest::Client,
    europe_pmc: String,
    arxiv: String,
}

impl FullTextRetriever {
    pub fn new(http: reqwest::Client) -> Self {
        Self {
            http,
            europe_pmc: EUROPE_PMC.to_string(),
            arxiv: ARXIV.to_string(),
        }
    }

    /// Retrieve full text for a paper, or `None` if no open-access copy is found.
    ///
    /// Europe PMC is tried first because it returns JATS XML, which already
    /// carries section structure; a PDF has to be reconstructed by GROBID.
    pub async fn retrieve(&self, paper: &Paper) -> Result<Option<FullText>> {
        if let Some(pmcid) = pmc_id(paper) {
            match self.europe_pmc_full_text(&pmcid).await {
                Ok(Some(full_text)) => return Ok(Some(full_text)),
                Ok(None) => tracing::debug!(%pmcid, "no open-access full text in Europe PMC"),
                Err(e) => tracing::warn!(%pmcid, error = %e, "Europe PMC failed"),
            }
        }

        if let Some(id) = arxiv_id(paper) {
            match self.arxiv_pdf(&id).await {
                Ok(Some(full_text)) => return Ok(Some(full_text)),
                Ok(None) => tracing::debug!(%id, "no arXiv PDF"),
                Err(e) => tracing::warn!(%id, error = %e, "arXiv failed"),
            }
        }

        Ok(None)
    }

    /// Fetch an explicit URL, for documents the automatic sources cannot reach.
    pub async fn fetch_url(&self, url: &str) -> Result<FullText> {
        let (bytes, media_type) = self.fetch(url).await?;
        Ok(FullText::new(bytes, &media_type, url.to_string()))
    }

    async fn europe_pmc_full_text(&self, pmcid: &str) -> Result<Option<FullText>> {
        let url = format!("{}/{}/fullTextXML", self.europe_pmc, pmcid);
        match self.fetch(&url).await {
            Ok((bytes, _)) => Ok(Some(FullText::new(bytes, "application/xml", url))),
            Err(Error::NotFound(_)) => Ok(None),
            Err(e) => Err(e),
        }
    }

    async fn arxiv_pdf(&self, id: &str) -> Result<Option<FullText>> {
        let url = format!("{}/{}", self.arxiv, id);
        match self.fetch(&url).await {
            Ok((bytes, _)) => Ok(Some(FullText::new(bytes, "application/pdf", url))),
            Err(Error::NotFound(_)) => Ok(None),
            Err(e) => Err(e),
        }
    }

    async fn fetch(&self, url: &str) -> Result<(Vec<u8>, String)> {
        let response = self
            .http
            .get(url)
            .send()
            .await
            .map_err(|e| Error::Provider(format!("full text: {e}")))?;

        if response.status() == reqwest::StatusCode::NOT_FOUND {
            return Err(Error::NotFound(url.to_string()));
        }
        if !response.status().is_success() {
            return Err(Error::Provider(format!(
                "full text: HTTP {} from {url}",
                response.status()
            )));
        }

        let media_type = response
            .headers()
            .get(reqwest::header::CONTENT_TYPE)
            .and_then(|v| v.to_str().ok())
            .unwrap_or("application/octet-stream")
            .split(';')
            .next()
            .unwrap_or("application/octet-stream")
            .to_string();

        let bytes = response
            .bytes()
            .await
            .map_err(|e| Error::Provider(format!("full text: {e}")))?;

        Ok((bytes.to_vec(), media_type))
    }
}

/// The PMC id, if this paper has one, which is what unlocks Europe PMC.
fn pmc_id(paper: &Paper) -> Option<String> {
    paper
        .sources
        .iter()
        .find(|s| s.kind == SourceKind::Pmc)
        .map(|s| s.external_id.clone())
}

/// The arXiv id, recovered either from a recorded source or from the DataCite
/// DOI arXiv mints for every preprint (`10.48550/arXiv.1706.03762`).
fn arxiv_id(paper: &Paper) -> Option<String> {
    if let Some(source) = paper.sources.iter().find(|s| s.kind == SourceKind::Arxiv) {
        return Some(source.external_id.trim_start_matches("arXiv:").to_string());
    }

    let doi = paper.doi.as_ref()?.to_ascii_lowercase();
    doi.strip_prefix("10.48550/arxiv.").map(str::to_string)
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::Utc;
    use eurepraxis_core::model::Source;

    fn paper_with(sources: Vec<(SourceKind, &str)>, doi: Option<&str>) -> Paper {
        Paper {
            id: Default::default(),
            title: "t".into(),
            abstract_text: None,
            doi: doi.map(str::to_string),
            authors: vec![],
            publication: None,
            sources: sources
                .into_iter()
                .map(|(kind, external_id)| Source {
                    id: Default::default(),
                    kind,
                    external_id: external_id.into(),
                    retrieved_at: Utc::now(),
                })
                .collect(),
        }
    }

    #[test]
    fn finds_the_pmc_id_that_unlocks_europe_pmc() {
        let paper = paper_with(
            vec![
                (SourceKind::PubMed, "PMID:1"),
                (SourceKind::Pmc, "PMC7759461"),
            ],
            None,
        );
        assert_eq!(pmc_id(&paper).as_deref(), Some("PMC7759461"));
        assert_eq!(pmc_id(&paper_with(vec![], None)), None);
    }

    #[test]
    fn recovers_an_arxiv_id_from_the_doi_arxiv_mints() {
        let paper = paper_with(vec![], Some("10.48550/arXiv.1706.03762"));
        assert_eq!(arxiv_id(&paper).as_deref(), Some("1706.03762"));
    }

    #[test]
    fn a_recorded_arxiv_source_wins_over_the_doi() {
        let paper = paper_with(
            vec![(SourceKind::Arxiv, "arXiv:2301.00001")],
            Some("10.48550/arXiv.1706.03762"),
        );
        assert_eq!(arxiv_id(&paper).as_deref(), Some("2301.00001"));
    }

    #[test]
    fn an_ordinary_doi_is_not_an_arxiv_id() {
        let paper = paper_with(vec![], Some("10.1038/s41586-020-2649-2"));
        assert_eq!(arxiv_id(&paper), None);
    }

    #[test]
    fn storage_keys_are_content_addressed_so_one_document_is_stored_once() {
        let a = FullText::new(b"same".to_vec(), "application/pdf", "https://a".into());
        let b = FullText::new(b"same".to_vec(), "application/pdf", "https://b".into());

        assert_eq!(a.storage_key(), b.storage_key());
        assert!(a.storage_key().ends_with(".pdf"));
    }

    #[test]
    fn xml_and_pdf_get_distinguishable_keys() {
        let xml = FullText::new(b"x".to_vec(), "application/xml", "https://a".into());
        assert!(xml.storage_key().ends_with(".xml"));
    }
}
