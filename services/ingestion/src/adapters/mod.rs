//! Provider adapters.
//!
//! Each normalizes into the core schema so the domain never learns that any of
//! them exist. One module per provider; `pmc`, `openalex`, `arxiv`,
//! `semantic_scholar` and `sciencedirect` follow the same shape.

pub mod crossref;
pub mod datacite;
pub mod europepmc;
pub mod pubmed;

pub use crossref::CrossrefAdapter;
pub use datacite::DataCiteAdapter;
pub use europepmc::EuropePmcAdapter;
pub use pubmed::PubMedAdapter;
