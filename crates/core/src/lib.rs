//! Eurepraxis domain core.
//!
//! This crate holds the normalized research schema and the **ports** the rest
//! of the system talks through. It deliberately knows nothing about PubMed,
//! OpenAlex, MongoDB, S3 or any LLM provider — those are adapters that live in
//! the service crates. See docs/ARCHITECTURE.md §3.2.

pub mod events;
pub mod model;
pub mod ports;

pub use eurepraxis_common::{ContentHash, EpistemicStatus, Error, Id, Result};
