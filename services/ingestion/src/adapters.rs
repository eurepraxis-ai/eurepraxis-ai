//! Provider adapters implementing `eurepraxis_core::ports::LiteratureProvider`.
//!
//! One module per provider: pubmed, pmc, ncbi, crossref, openalex, arxiv,
//! semantic_scholar, sciencedirect. Each normalizes into the core schema so the
//! domain never learns that any of them exist.
