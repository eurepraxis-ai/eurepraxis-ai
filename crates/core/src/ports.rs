//! Ports. The domain depends on these traits; adapters implement them.
//!
//! This boundary matters more to Eurepraxis than DDD itself, because the system
//! has an unusually large external-dependency surface and those APIs change.
//! See docs/ARCHITECTURE.md §3.2.

use crate::model::{Citation, Document, Paper, Passage, SearchQuery};
use async_trait::async_trait;
use eurepraxis_common::{Id, Result};

/// Implemented by `PubMedAdapter`, `OpenAlexAdapter`, `ElsevierAdapter`, ...
#[async_trait]
pub trait LiteratureProvider: Send + Sync {
    fn name(&self) -> &'static str;

    async fn search(&self, query: &SearchQuery) -> Result<Vec<Paper>>;

    /// Resolve a free-form reference (DOI, PMID, title, URL) to a paper.
    async fn resolve(&self, reference: &str) -> Result<Option<Paper>>;

    async fn citations(&self, paper: Id<Paper>) -> Result<Vec<Citation>>;
}

/// Implemented by `S3Storage`, `MinioStorage`, ...
#[async_trait]
pub trait ObjectStorage: Send + Sync {
    async fn put(&self, key: &str, bytes: Vec<u8>) -> Result<()>;
    async fn get(&self, key: &str) -> Result<Vec<u8>>;
}

/// Implemented by `MongoRepository`.
#[async_trait]
pub trait DocumentStore: Send + Sync {
    async fn upsert_paper(&self, paper: &Paper) -> Result<Id<Paper>>;
    async fn upsert_document(&self, document: &Document) -> Result<Id<Document>>;
    async fn passages(&self, document: Id<Document>) -> Result<Vec<Passage>>;
}

/// GROBID-backed in practice: PDF -> TEI/XML -> structured paper -> passages.
#[async_trait]
pub trait DocumentParser: Send + Sync {
    async fn parse(&self, document: &Document, bytes: &[u8]) -> Result<Vec<Passage>>;
}
