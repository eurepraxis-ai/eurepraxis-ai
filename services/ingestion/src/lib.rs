//! Ingestion: normalize inbound references and documents into the core schema.
//!
//! Rust owns this because the pipeline may eventually process millions of
//! documents. Adapters for individual providers live here, behind the
//! `LiteratureProvider` port.

use eurepraxis_core::model::{Document, Paper};
use eurepraxis_core::{ContentHash, Result};

pub mod adapters;

/// Deduplicate papers arriving from multiple providers by document content
/// hash, keeping the first occurrence.
pub fn deduplicate(documents: Vec<Document>) -> Vec<Document> {
    let mut seen: std::collections::HashSet<ContentHash> = std::collections::HashSet::new();
    documents
        .into_iter()
        .filter(|d| seen.insert(d.content_hash.clone()))
        .collect()
}

/// Merge provider records for the same paper, preferring the richer record.
pub fn merge(into: &mut Paper, other: Paper) -> Result<()> {
    if into.abstract_text.is_none() {
        into.abstract_text = other.abstract_text;
    }
    if into.doi.is_none() {
        into.doi = other.doi;
    }
    if into.authors.is_empty() {
        into.authors = other.authors;
    }
    into.sources.extend(other.sources);
    Ok(())
}
