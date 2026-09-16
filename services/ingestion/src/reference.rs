//! Parsing the free-form references a user actually types.
//!
//! `eurepraxis resolve` accepts whatever is to hand: a bare DOI, a doi.org URL,
//! a PMID, a PubMed URL, or a title. Normalizing that here keeps the guesswork
//! out of the provider adapters.

use std::fmt;
use std::str::FromStr;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Reference {
    Doi(String),
    Pmid(String),
    /// Anything else: treated as a title/keyword search.
    Query(String),
}

impl Reference {
    /// The string an adapter should send upstream.
    pub fn term(&self) -> &str {
        match self {
            Self::Doi(v) | Self::Pmid(v) | Self::Query(v) => v,
        }
    }

    pub fn as_doi(&self) -> Option<&str> {
        match self {
            Self::Doi(v) => Some(v),
            _ => None,
        }
    }
}

impl FromStr for Reference {
    type Err = std::convert::Infallible;

    fn from_str(raw: &str) -> Result<Self, Self::Err> {
        let s = raw.trim();

        // PMID:12345678 / pmid 12345678
        if let Some(rest) = s
            .strip_prefix("PMID:")
            .or_else(|| s.strip_prefix("pmid:"))
            .or_else(|| s.strip_prefix("PMID "))
        {
            let digits = rest.trim();
            if is_pmid(digits) {
                return Ok(Self::Pmid(digits.to_string()));
            }
        }

        // https://pubmed.ncbi.nlm.nih.gov/12345678/
        if let Some(rest) = s.split("pubmed.ncbi.nlm.nih.gov/").nth(1) {
            let digits = rest.trim_end_matches('/');
            if is_pmid(digits) {
                return Ok(Self::Pmid(digits.to_string()));
            }
        }

        // Strip any doi.org resolver prefix, then look for a DOI anywhere.
        let stripped = s
            .strip_prefix("https://doi.org/")
            .or_else(|| s.strip_prefix("http://doi.org/"))
            .or_else(|| s.strip_prefix("https://dx.doi.org/"))
            .or_else(|| s.strip_prefix("doi:"))
            .or_else(|| s.strip_prefix("DOI:"))
            .unwrap_or(s)
            .trim();

        if is_doi(stripped) {
            return Ok(Self::Doi(stripped.to_string()));
        }

        if is_pmid(stripped) {
            return Ok(Self::Pmid(stripped.to_string()));
        }

        Ok(Self::Query(s.to_string()))
    }
}

impl fmt::Display for Reference {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Doi(v) => write!(f, "doi:{v}"),
            Self::Pmid(v) => write!(f, "PMID:{v}"),
            Self::Query(v) => write!(f, "{v}"),
        }
    }
}

/// A DOI is `10.<registrant>/<suffix>`.
fn is_doi(s: &str) -> bool {
    let Some(rest) = s.strip_prefix("10.") else {
        return false;
    };
    match rest.split_once('/') {
        Some((registrant, suffix)) => {
            !registrant.is_empty()
                && registrant.chars().all(|c| c.is_ascii_digit() || c == '.')
                && !suffix.is_empty()
        }
        None => false,
    }
}

/// PMIDs are short digit strings; anything longer is not one.
fn is_pmid(s: &str) -> bool {
    !s.is_empty() && s.len() <= 8 && s.chars().all(|c| c.is_ascii_digit())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(s: &str) -> Reference {
        s.parse().unwrap()
    }

    #[test]
    fn recognises_bare_and_prefixed_dois() {
        let expected = Reference::Doi("10.1038/s41586-020-2649-2".into());
        assert_eq!(parse("10.1038/s41586-020-2649-2"), expected);
        assert_eq!(parse("https://doi.org/10.1038/s41586-020-2649-2"), expected);
        assert_eq!(parse("doi:10.1038/s41586-020-2649-2"), expected);
        assert_eq!(parse("  10.1038/s41586-020-2649-2  "), expected);
    }

    #[test]
    fn recognises_pmids_in_every_form_users_type() {
        let expected = Reference::Pmid("32015507".into());
        assert_eq!(parse("PMID:32015507"), expected);
        assert_eq!(parse("32015507"), expected);
        assert_eq!(parse("https://pubmed.ncbi.nlm.nih.gov/32015507/"), expected);
    }

    #[test]
    fn falls_back_to_a_title_query() {
        assert_eq!(
            parse("CRISPR screening in primary human cells"),
            Reference::Query("CRISPR screening in primary human cells".into())
        );
    }

    #[test]
    fn a_long_digit_string_is_not_a_pmid() {
        assert!(matches!(parse("1234567890123"), Reference::Query(_)));
    }

    #[test]
    fn a_doi_without_a_suffix_is_not_a_doi() {
        assert!(matches!(parse("10.1038"), Reference::Query(_)));
        assert!(matches!(parse("10.1038/"), Reference::Query(_)));
    }
}
