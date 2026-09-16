//! Resolution: a free-form reference becomes one normalized `Paper`.
//!
//! No single provider returns a complete record. Crossref is authoritative for
//! the DOI, venue and full author names but often omits the abstract; PubMed
//! supplies the PMID and biomedical coverage but abbreviates authors and
//! returns no abstract at all in summary records. Resolution therefore queries
//! both and merges, rather than trusting whichever answered first.

use eurepraxis_core::Result;
use eurepraxis_core::model::Paper;

use crate::adapters::{CrossrefAdapter, DataCiteAdapter, PubMedAdapter};
use crate::merge;
use crate::reference::Reference;

pub struct Resolver {
    crossref: CrossrefAdapter,
    datacite: DataCiteAdapter,
    pubmed: PubMedAdapter,
}

impl Resolver {
    pub fn new(http: reqwest::Client) -> Self {
        Self {
            crossref: CrossrefAdapter::new(http.clone()),
            datacite: DataCiteAdapter::new(http.clone()),
            pubmed: PubMedAdapter::new(http),
        }
    }

    pub fn with_adapters(
        crossref: CrossrefAdapter,
        datacite: DataCiteAdapter,
        pubmed: PubMedAdapter,
    ) -> Self {
        Self {
            crossref,
            datacite,
            pubmed,
        }
    }

    /// Resolve a reference against every provider, merging what comes back.
    ///
    /// A provider failing is not fatal: one provider being down should degrade
    /// the record, not the investigation. Failures are traced and dropped.
    pub async fn resolve(&self, reference: &Reference) -> Result<Option<Paper>> {
        let (crossref, datacite, pubmed) = tokio::join!(
            self.crossref.resolve(reference),
            self.datacite.resolve(reference),
            self.pubmed.resolve(reference),
        );

        let mut candidates: Vec<Paper> = Vec::new();

        match crossref {
            Ok(Some(paper)) => candidates.push(paper),
            Ok(None) => {}
            Err(e) => tracing::warn!(provider = "crossref", error = %e, "provider failed"),
        }
        match datacite {
            Ok(Some(paper)) => candidates.push(paper),
            Ok(None) => {}
            Err(e) => tracing::warn!(provider = "datacite", error = %e, "provider failed"),
        }
        match pubmed {
            Ok(Some(paper)) => candidates.push(paper),
            Ok(None) => {}
            Err(e) => tracing::warn!(provider = "pubmed", error = %e, "provider failed"),
        }

        let mut iter = candidates.into_iter();
        let Some(mut paper) = iter.next() else {
            return Ok(None);
        };
        for other in iter {
            merge(&mut paper, other);
        }

        Ok(Some(paper))
    }
}
