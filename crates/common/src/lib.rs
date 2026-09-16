//! Shared primitives for Eurepraxis: identifiers, content hashing, epistemic
//! status and error types. No domain logic and no external dependencies live
//! here — see `eurepraxis-core` for the domain.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::fmt;
use uuid::Uuid;

/// A typed identifier. The phantom tag prevents a `Id<Claim>` from being passed
/// where an `Id<Evidence>` is expected, which matters when traversing the
/// evidence chain.
#[derive(Debug, Serialize, Deserialize)]
#[serde(transparent)]
pub struct Id<T> {
    value: Uuid,
    #[serde(skip)]
    _tag: std::marker::PhantomData<fn() -> T>,
}

impl<T> Id<T> {
    pub fn new() -> Self {
        Self {
            value: Uuid::new_v4(),
            _tag: std::marker::PhantomData,
        }
    }

    pub fn as_uuid(&self) -> Uuid {
        self.value
    }
}

impl<T> Default for Id<T> {
    fn default() -> Self {
        Self::new()
    }
}

impl<T> Clone for Id<T> {
    fn clone(&self) -> Self {
        *self
    }
}

impl<T> Copy for Id<T> {}

impl<T> PartialEq for Id<T> {
    fn eq(&self, other: &Self) -> bool {
        self.value == other.value
    }
}

impl<T> Eq for Id<T> {}

impl<T> std::hash::Hash for Id<T> {
    fn hash<H: std::hash::Hasher>(&self, state: &mut H) {
        self.value.hash(state);
    }
}

impl<T> fmt::Display for Id<T> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.value)
    }
}

/// Epistemic status of any statement the system produces.
///
/// Eurepraxis must never blur what is known into what is proposed. Every
/// surfaced statement carries one of these. See docs/DOMAIN-MODEL.md §6.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum EpistemicStatus {
    /// Directly extracted from a source passage.
    Evidence,
    /// Corroborated across sources.
    EstablishedFinding,
    /// Derived by the system from evidence.
    Inference,
    /// Proposed, testable, unverified.
    Hypothesis,
    /// Suggested research direction.
    Proposal,
}

impl fmt::Display for EpistemicStatus {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let label = match self {
            Self::Evidence => "[EVIDENCE]",
            Self::EstablishedFinding => "[ESTABLISHED FINDING]",
            Self::Inference => "[INFERENCE]",
            Self::Hypothesis => "[HYPOTHESIS]",
            Self::Proposal => "[PROPOSAL]",
        };
        f.write_str(label)
    }
}

/// Content-addressed hash of a retrieved document, used for deduplication
/// across connectors that return the same paper from different providers.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(transparent)]
pub struct ContentHash(String);

impl ContentHash {
    pub fn of(bytes: &[u8]) -> Self {
        Self(format!("{:x}", Sha256::digest(bytes)))
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl fmt::Display for ContentHash {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("not found: {0}")]
    NotFound(String),
    #[error("invalid identifier: {0}")]
    InvalidIdentifier(String),
    #[error("upstream provider failed: {0}")]
    Provider(String),
    #[error(transparent)]
    Other(#[from] anyhow_compat::BoxError),
}

/// Minimal boxed-error shim so `eurepraxis-common` stays dependency-light.
pub mod anyhow_compat {
    pub type BoxError = Box<dyn std::error::Error + Send + Sync>;
}

pub type Result<T> = std::result::Result<T, Error>;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn epistemic_status_renders_report_labels() {
        assert_eq!(EpistemicStatus::Evidence.to_string(), "[EVIDENCE]");
        assert_eq!(
            EpistemicStatus::EstablishedFinding.to_string(),
            "[ESTABLISHED FINDING]"
        );
    }

    #[test]
    fn content_hash_is_stable_and_distinguishing() {
        assert_eq!(ContentHash::of(b"paper"), ContentHash::of(b"paper"));
        assert_ne!(ContentHash::of(b"paper"), ContentHash::of(b"Paper"));
    }

    #[test]
    fn ids_are_unique() {
        let a: Id<()> = Id::new();
        let b: Id<()> = Id::new();
        assert_ne!(a, b);
    }
}
