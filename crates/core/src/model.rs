//! The normalized schema every connector must produce.
//!
//! No provider gets to shape the core: Telegram, PubMed, PMC, NCBI,
//! ScienceDirect, Crossref, OpenAlex, arXiv, Semantic Scholar, news and web
//! connectors all normalize into these types.

use chrono::{DateTime, Utc};
use eurepraxis_common::{ContentHash, Id};
use serde::{Deserialize, Serialize};
use url::Url;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SourceKind {
    PubMed,
    Pmc,
    Ncbi,
    ScienceDirect,
    Crossref,
    OpenAlex,
    Arxiv,
    SemanticScholar,
    DataCite,
    Telegram,
    News,
    Web,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Source {
    pub id: Id<Source>,
    pub kind: SourceKind,
    /// Provider-native identifier, e.g. `PMID:12345678` or a DOI.
    pub external_id: String,
    pub retrieved_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Author {
    pub id: Id<Author>,
    pub full_name: String,
    pub affiliations: Vec<String>,
    pub orcid: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Publication {
    pub id: Id<Publication>,
    pub venue: String,
    pub year: Option<i32>,
    pub issn: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Paper {
    pub id: Id<Paper>,
    pub title: String,
    pub abstract_text: Option<String>,
    pub doi: Option<String>,
    pub authors: Vec<Author>,
    pub publication: Option<Publication>,
    pub sources: Vec<Source>,
}

/// A retrieved artifact backing a paper — typically a PDF in object storage.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Document {
    pub id: Id<Document>,
    pub paper_id: Id<Paper>,
    pub location: Url,
    /// Used to deduplicate the same paper arriving via different providers.
    pub content_hash: ContentHash,
    pub media_type: String,
}

/// A directed citation edge in the citation graph.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Citation {
    pub id: Id<Citation>,
    pub citing: Id<Paper>,
    pub cited: Id<Paper>,
}

/// Where in a document a claim was found. Section- and page-level provenance is
/// what GROBID parsing exists to make possible.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Location {
    pub section: Option<String>,
    pub page: Option<u32>,
}

/// An addressable span of a parsed document — the anchor of the evidence chain.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Passage {
    pub id: Id<Passage>,
    pub document_id: Id<Document>,
    pub ordinal: u32,
    pub text: String,
    pub location: Location,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SearchQuery {
    pub text: String,
    pub limit: usize,
    pub year_from: Option<i32>,
    pub year_to: Option<i32>,
}

impl SearchQuery {
    pub fn new(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            limit: 25,
            year_from: None,
            year_to: None,
        }
    }
}
