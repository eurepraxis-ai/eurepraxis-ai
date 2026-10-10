//! Ingestion: normalize inbound references and documents into the core schema.
//!
//! Rust owns this because the pipeline may eventually process millions of
//! documents. Provider adapters live here, behind the ports declared in
//! `eurepraxis-core`, so the domain never learns that PubMed exists.

use std::collections::HashSet;

use eurepraxis_common::ContentHash;
use eurepraxis_core::model::{Document, Paper};

pub mod adapters;
pub mod bus;
pub mod fulltext;
pub mod reference;
pub mod resolve;
pub mod storage;
pub mod store;

pub use fulltext::{FullText, FullTextRetriever};
pub use reference::Reference;
pub use resolve::Resolver;
pub use storage::{LocalStorage, S3Storage, Storage};
pub use store::MongoRepository;

/// Deduplicate documents by content hash, keeping the first occurrence.
///
/// The same PDF routinely arrives from several providers; hashing the bytes is
/// what makes them converge.
pub fn deduplicate(documents: Vec<Document>) -> Vec<Document> {
    let mut seen: HashSet<ContentHash> = HashSet::new();
    documents
        .into_iter()
        .filter(|d| seen.insert(d.content_hash.clone()))
        .collect()
}

/// Merge a second provider's record for the same work into `into`.
///
/// Providers disagree in predictable ways, so the rules are deliberate rather
/// than "last write wins":
///
/// - **Absent fields are filled, present fields are kept.** The first provider
///   queried is not privileged; whichever record has the data supplies it.
/// - **Author lists prefer the longer one.** PubMed summaries abbreviate names
///   to `Harris CR`, Crossref gives `Charles R. Harris`, and Crossref alone
///   carries affiliations and ORCIDs.
/// - **Sources always union.** Provenance must record every provider the work
///   was seen in, never just the one that happened to answer first.
pub fn merge(into: &mut Paper, other: Paper) {
    if into.title.is_empty() {
        into.title = other.title;
    }
    if into.abstract_text.is_none() {
        into.abstract_text = other.abstract_text;
    }
    if into.doi.is_none() {
        into.doi = other.doi;
    }
    if into.publication.is_none() {
        into.publication = other.publication;
    }

    // Richer author records win: only Crossref supplies affiliations and ORCIDs.
    if richness(&other.authors) > richness(&into.authors) {
        into.authors = other.authors;
    }

    let known: HashSet<String> = into.sources.iter().map(|s| s.external_id.clone()).collect();
    into.sources.extend(
        other
            .sources
            .into_iter()
            .filter(|s| !known.contains(&s.external_id)),
    );
}

/// How much an author list actually tells us, used to choose between providers.
fn richness(authors: &[eurepraxis_core::model::Author]) -> usize {
    authors
        .iter()
        .map(|a| {
            a.full_name.len()
                + a.affiliations.iter().map(String::len).sum::<usize>()
                + usize::from(a.orcid.is_some())
        })
        .sum()
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::Utc;
    use eurepraxis_core::model::{Author, Publication, Source, SourceKind};

    fn source(kind: SourceKind, external_id: &str) -> Source {
        Source {
            id: Default::default(),
            kind,
            external_id: external_id.into(),
            retrieved_at: Utc::now(),
        }
    }

    fn crossref_record() -> Paper {
        Paper {
            id: Default::default(),
            title: "Array programming with NumPy".into(),
            abstract_text: None, // Crossref frequently omits it
            doi: Some("10.1038/s41586-020-2649-2".into()),
            authors: vec![Author {
                id: Default::default(),
                full_name: "Charles R. Harris".into(),
                affiliations: vec!["Independent researcher".into()],
                orcid: Some("0000-0002-6001-1187".into()),
            }],
            publication: Some(Publication {
                id: Default::default(),
                venue: "Nature".into(),
                year: Some(2020),
                issn: None,
            }),
            sources: vec![source(
                SourceKind::Crossref,
                "doi:10.1038/s41586-020-2649-2",
            )],
        }
    }

    fn pubmed_record() -> Paper {
        Paper {
            id: Default::default(),
            title: "Array programming with NumPy".into(),
            abstract_text: Some("Array programming provides...".into()),
            doi: None, // PubMed summaries sometimes lack it
            authors: vec![Author {
                id: Default::default(),
                full_name: "Harris CR".into(), // abbreviated
                affiliations: vec![],
                orcid: None,
            }],
            publication: None,
            sources: vec![source(SourceKind::PubMed, "PMID:32939066")],
        }
    }

    #[test]
    fn merging_fills_gaps_in_both_directions() {
        let mut paper = crossref_record();
        merge(&mut paper, pubmed_record());

        // Crossref supplied the DOI and venue, PubMed supplied the abstract.
        assert_eq!(paper.doi.as_deref(), Some("10.1038/s41586-020-2649-2"));
        assert_eq!(paper.publication.unwrap().venue, "Nature");
        assert_eq!(
            paper.abstract_text.as_deref(),
            Some("Array programming provides...")
        );
    }

    #[test]
    fn merging_keeps_the_richer_author_list_whichever_side_it_is_on() {
        let mut from_crossref = crossref_record();
        merge(&mut from_crossref, pubmed_record());
        assert_eq!(from_crossref.authors[0].full_name, "Charles R. Harris");

        // The same holds when the poorer record is merged into first.
        let mut from_pubmed = pubmed_record();
        merge(&mut from_pubmed, crossref_record());
        assert_eq!(from_pubmed.authors[0].full_name, "Charles R. Harris");
        assert_eq!(
            from_pubmed.authors[0].orcid.as_deref(),
            Some("0000-0002-6001-1187")
        );
    }

    #[test]
    fn merging_unions_provenance_rather_than_replacing_it() {
        let mut paper = crossref_record();
        merge(&mut paper, pubmed_record());

        let ids: Vec<&str> = paper
            .sources
            .iter()
            .map(|s| s.external_id.as_str())
            .collect();
        assert_eq!(ids, vec!["doi:10.1038/s41586-020-2649-2", "PMID:32939066"]);
    }

    #[test]
    fn merging_the_same_provider_twice_does_not_duplicate_a_source() {
        let mut paper = crossref_record();
        merge(&mut paper, crossref_record());

        assert_eq!(paper.sources.len(), 1);
    }

    #[test]
    fn deduplicates_documents_by_content_hash() {
        let paper_id = Default::default();
        let make = |bytes: &[u8], location: &str| Document {
            id: Default::default(),
            paper_id,
            location: location.parse().unwrap(),
            content_hash: ContentHash::of(bytes),
            media_type: "application/pdf".into(),
        };

        let documents = vec![
            make(b"same", "https://a.example/p.pdf"),
            make(b"same", "https://b.example/p.pdf"),
            make(b"other", "https://c.example/p.pdf"),
        ];

        assert_eq!(deduplicate(documents).len(), 2);
    }
}
