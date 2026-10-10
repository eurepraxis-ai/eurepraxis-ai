//! MongoDB adapter implementing document storage.
//!
//! The domain model is mapped to a storage document rather than persisted
//! directly: identifiers become strings, and papers are keyed on DOI when one
//! exists so the same work arriving from two providers converges on one record.

use eurepraxis_core::model::Paper;
use eurepraxis_core::{EpistemicStatus, Error, Result};
use mongodb::bson::{Bson, Document as BsonDocument, doc};
use mongodb::options::IndexOptions;
use mongodb::{Client, Collection, IndexModel};
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};

const PAPERS: &str = "papers";
const DOCUMENTS: &str = "documents";
const PASSAGES: &str = "passages";
const CLAIMS: &str = "claims";
const RELATIONS: &str = "relations";
const FINDINGS: &str = "findings";
const GAPS: &str = "gaps";
const PROBLEMS: &str = "problems";
const SOLUTIONS: &str = "solutions";
const HYPOTHESES: &str = "hypotheses";
const EXPERIMENTS: &str = "experiments";
const LIMITATIONS: &str = "limitations";
const RUNS: &str = "runs";
const EVENTS: &str = "events";
const REPORTS: &str = "reports";
const LEADS: &str = "leads";
const CITATIONS: &str = "citations";

/// Storage representation of a `Paper`.
///
/// Kept distinct from the domain type so that a change to the storage schema
/// never forces a change to the research domain.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PaperDocument {
    #[serde(rename = "_id")]
    pub id: String,
    pub title: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub doi: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub abstract_text: Option<String>,
    pub authors: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub venue: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub year: Option<i32>,
    /// Every provider this work was seen in, e.g. `["doi:10.1038/...", "PMID:1"]`.
    pub source_ids: Vec<String>,
}

impl From<&Paper> for PaperDocument {
    fn from(paper: &Paper) -> Self {
        Self {
            id: paper.id.to_string(),
            title: paper.title.clone(),
            doi: paper.doi.clone(),
            abstract_text: paper.abstract_text.clone(),
            authors: paper.authors.iter().map(|a| a.full_name.clone()).collect(),
            venue: paper.publication.as_ref().map(|p| p.venue.clone()),
            year: paper.publication.as_ref().and_then(|p| p.year),
            source_ids: paper
                .sources
                .iter()
                .map(|s| s.external_id.clone())
                .collect(),
        }
    }
}

/// Storage representation of a retrieved document.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DocumentRecord {
    /// The content hash, used as the `_id`: the same bytes are one document,
    /// however many providers served them.
    #[serde(rename = "_id")]
    pub content_hash: String,
    pub paper_id: String,
    pub storage_key: String,
    pub media_type: String,
    pub retrieved_from: String,
    pub bytes: i64,
    /// Set once the document has been parsed into passages.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub passages: Option<i64>,
}

pub struct MongoRepository {
    db: mongodb::Database,
    papers: Collection<PaperDocument>,
    documents: Collection<DocumentRecord>,
}

impl MongoRepository {
    pub async fn connect(uri: &str, database: &str) -> Result<Self> {
        let client = Client::with_uri_str(uri)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let db = client.database(database);
        let repository = Self {
            papers: db.collection(PAPERS),
            documents: db.collection(DOCUMENTS),
            db,
        };
        repository.ensure_indexes().await?;
        Ok(repository)
    }

    /// A sparse unique index on `doi` is what makes DOI-keyed upserts safe.
    async fn ensure_indexes(&self) -> Result<()> {
        let index = IndexModel::builder()
            .keys(doc! { "doi": 1 })
            .options(
                IndexOptions::builder()
                    .unique(true)
                    .sparse(true)
                    .name("doi_unique".to_string())
                    .build(),
            )
            .build();

        self.papers
            .create_index(index)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }

    /// Upsert a paper, keyed on DOI when present and on id otherwise.
    ///
    /// Returns the id of the stored record, which is *not* necessarily the id
    /// of the paper passed in: when this work is already known, the existing
    /// record keeps its identity and the incoming record is merged into it.
    pub async fn upsert_paper(&self, paper: &Paper) -> Result<String> {
        let document = PaperDocument::from(paper);
        let filter = Self::identity_filter(&document);

        if let Some(existing) = self.find_one(filter.clone()).await? {
            self.merge_into(filter, &document).await?;
            return Ok(existing.id);
        }

        match self.papers.insert_one(&document).await {
            Ok(_) => Ok(document.id),
            // Another writer won the race on the unique DOI index; merge instead
            // of failing, since both writers describe the same work.
            Err(e) if is_duplicate_key(&e) => {
                self.merge_into(filter.clone(), &document).await?;
                Ok(self
                    .find_one(filter)
                    .await?
                    .map(|d| d.id)
                    .unwrap_or(document.id))
            }
            Err(e) => Err(Error::Provider(format!("mongodb: {e}"))),
        }
    }

    async fn find_one(&self, filter: BsonDocument) -> Result<Option<PaperDocument>> {
        self.papers
            .find_one(filter)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))
    }

    async fn merge_into(&self, filter: BsonDocument, document: &PaperDocument) -> Result<()> {
        self.papers
            .update_one(filter, Self::merge_pipeline(document))
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }

    /// The update applied when a work is already known.
    ///
    /// Expressed as an aggregation pipeline because the rules are conditional,
    /// and a plain `$set` gets them all wrong:
    ///
    /// - **Provenance unions.** A record must never lose a provider it was seen
    ///   in. Overwriting `source_ids` silently destroys the first link of the
    ///   evidence chain, which is the one thing this system cannot do.
    /// - **Richer author lists win.** Re-resolving via PubMed must not replace
    ///   Crossref's full names with abbreviated ones.
    /// - **Optional fields fill gaps only.** A present abstract is never
    ///   replaced by a record that happens not to carry one.
    fn merge_pipeline(document: &PaperDocument) -> Vec<BsonDocument> {
        let authors: Vec<Bson> = document.authors.iter().cloned().map(Bson::String).collect();
        let sources: Vec<Bson> = document
            .source_ids
            .iter()
            .cloned()
            .map(Bson::String)
            .collect();

        // How much the incoming author list tells us, compared against the
        // stored one the same way.
        let incoming_richness: i64 = document
            .authors
            .iter()
            .map(|a| a.chars().count() as i64)
            .sum();
        let stored_richness = doc! {
            "$reduce": {
                "input": { "$ifNull": ["$authors", []] },
                "initialValue": 0,
                "in": { "$add": ["$$value", { "$strLenCP": "$$this" }] },
            }
        };

        let mut set = doc! {
            "source_ids": { "$setUnion": [{ "$ifNull": ["$source_ids", []] }, sources] },
            "authors": {
                "$cond": [
                    { "$gt": [incoming_richness, stored_richness] },
                    authors.clone(),
                    { "$ifNull": ["$authors", authors] },
                ]
            },
        };

        for (field, value) in [
            ("doi", document.doi.clone()),
            ("abstract_text", document.abstract_text.clone()),
            ("venue", document.venue.clone()),
        ] {
            if let Some(value) = value {
                set.insert(field, doc! { "$ifNull": [format!("${field}"), value] });
            }
        }
        if let Some(year) = document.year {
            set.insert("year", doc! { "$ifNull": ["$year", year] });
        }
        if !document.title.is_empty() {
            set.insert(
                "title",
                doc! { "$cond": [{ "$gt": [{ "$strLenCP": { "$ifNull": ["$title", ""] } }, 0] }, "$title", &document.title] },
            );
        }

        vec![doc! { "$set": set }]
    }

    /// Record a retrieved document, keyed on its content hash.
    pub async fn upsert_document(&self, record: &DocumentRecord) -> Result<()> {
        let mut fields = mongodb::bson::to_document(record)
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        fields.remove("_id");

        self.documents
            .update_one(
                doc! { "_id": &record.content_hash },
                vec![doc! { "$set": fields }],
            )
            .with_options(
                mongodb::options::UpdateOptions::builder()
                    .upsert(true)
                    .build(),
            )
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }

    pub async fn find_by_doi(&self, doi: &str) -> Result<Option<PaperDocument>> {
        self.papers
            .find_one(doc! { "doi": doi })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))
    }

    /// Two records for the same DOI are the same work, whatever their ids.
    fn identity_filter(document: &PaperDocument) -> BsonDocument {
        match &document.doi {
            Some(doi) => doc! { "doi": doi },
            None => doc! { "_id": &document.id },
        }
    }
}

fn is_duplicate_key(error: &mongodb::error::Error) -> bool {
    matches!(
        *error.kind,
        mongodb::error::ErrorKind::Write(mongodb::error::WriteFailure::WriteError(
            mongodb::error::WriteError { code: 11000, .. }
        ))
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use eurepraxis_core::model::{Author, Publication};

    fn paper() -> Paper {
        Paper {
            id: Default::default(),
            title: "Array programming with NumPy".into(),
            abstract_text: Some("Array programming provides...".into()),
            doi: Some("10.1038/s41586-020-2649-2".into()),
            authors: vec![Author {
                id: Default::default(),
                full_name: "Charles R. Harris".into(),
                affiliations: vec![],
                orcid: None,
            }],
            publication: Some(Publication {
                id: Default::default(),
                venue: "Nature".into(),
                year: Some(2020),
                issn: None,
            }),
            sources: vec![],
        }
    }

    #[test]
    fn flattens_a_paper_into_its_storage_shape() {
        let document = PaperDocument::from(&paper());

        assert_eq!(document.venue.as_deref(), Some("Nature"));
        assert_eq!(document.year, Some(2020));
        assert_eq!(document.authors, vec!["Charles R. Harris"]);
    }

    #[test]
    fn papers_with_a_doi_are_keyed_on_it_not_on_their_id() {
        let document = PaperDocument::from(&paper());

        let filter = MongoRepository::identity_filter(&document);
        assert_eq!(filter, doc! { "doi": "10.1038/s41586-020-2649-2" });
    }

    #[test]
    fn the_merge_never_writes_the_immutable_id() {
        // `_id` is immutable, so a merge that touches it fails outright: the
        // incoming record always carries a fresh UUID.
        let pipeline = MongoRepository::merge_pipeline(&PaperDocument::from(&paper()));
        let set = pipeline[0].get_document("$set").unwrap();

        assert!(!set.contains_key("_id"));
    }

    #[test]
    fn the_merge_unions_provenance_rather_than_overwriting_it() {
        // Overwriting source_ids destroys the first link of the evidence chain.
        let mut document = PaperDocument::from(&paper());
        document.source_ids = vec!["PMID:32939066".into()];

        let pipeline = MongoRepository::merge_pipeline(&document);
        let set = pipeline[0].get_document("$set").unwrap();

        assert!(
            set.get_document("source_ids")
                .unwrap()
                .contains_key("$setUnion")
        );
    }

    #[test]
    fn the_merge_leaves_fields_it_has_nothing_for_alone() {
        let mut p = paper();
        p.abstract_text = None;
        let document = PaperDocument::from(&p);

        let pipeline = MongoRepository::merge_pipeline(&document);
        let set = pipeline[0].get_document("$set").unwrap();

        assert!(!set.contains_key("abstract_text"));
    }

    #[test]
    fn the_merge_chooses_between_author_lists_by_richness() {
        let pipeline = MongoRepository::merge_pipeline(&PaperDocument::from(&paper()));
        let set = pipeline[0].get_document("$set").unwrap();

        assert!(set.get_document("authors").unwrap().contains_key("$cond"));
    }

    #[test]
    fn papers_without_a_doi_fall_back_to_their_id() {
        let mut paper = paper();
        paper.doi = None;
        let document = PaperDocument::from(&paper);

        let filter = MongoRepository::identity_filter(&document);
        assert_eq!(filter, doc! { "_id": document.id });
    }
}

/// Storage representation of a passage, as the document worker writes it.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PassageRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub document_id: String,
    pub paper_id: String,
    pub ordinal: i64,
    pub text: String,
    pub section: Option<String>,
    pub page: Option<i64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LocationRecord {
    pub section: Option<String>,
    pub page: Option<i64>,
    pub passage_ordinal: Option<i64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProvenanceRecord {
    pub source: String,
    #[serde(default)]
    pub location: Option<LocationRecord>,
    pub evidence_type: Option<String>,
    pub confidence: f64,
    pub extracted_by: Option<String>,
}

/// Storage representation of a claim, as the research worker writes it.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ClaimRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub passage_id: String,
    pub document_id: String,
    pub paper_id: String,
    pub statement: String,
    pub quote: String,
    pub status: EpistemicStatus,
    pub provenance: ProvenanceRecord,
}

/// Everything needed to explain why a claim is held, gathered in one pass.
#[derive(Debug, Clone)]
pub struct Explanation {
    pub claim: ClaimRecord,
    pub passage: Option<PassageRecord>,
    pub document: Option<DocumentRecord>,
    pub paper: Option<PaperDocument>,
}

/// A stored node and the records it was derived from.
///
/// Resolution prefers a problem, then a gap, then a finding, then a claim, so
/// `explain` can start at the question the system exists to answer.
#[derive(Debug, Clone)]
pub enum Explained {
    Experiment(ExperimentChain),
    Hypothesis(HypothesisChain),
    Solution(SolutionChain),
    Problem(ProblemChain),
    Gap(GapChain),
    Finding(FindingChain),
    Claim(Explanation),
}

/// A proposed experiment and the hypothesis it would test.
#[derive(Debug, Clone)]
pub struct ExperimentChain {
    pub experiment: ExperimentRecord,
    pub hypothesis: Option<HypothesisChain>,
}

/// A hypothesis and the problem chain it was proposed from.
#[derive(Debug, Clone)]
pub struct HypothesisChain {
    pub hypothesis: HypothesisRecord,
    pub problem: Option<ProblemChain>,
}

/// A surveyed solution, the claims it cites, and the problem it addresses.
#[derive(Debug, Clone)]
pub struct SolutionChain {
    pub solution: SolutionRecord,
    pub claims: Vec<ClaimRecord>,
    pub problem: Option<ProblemChain>,
}

/// A problem, the gap it cites, and the finding and limitations under that gap.
#[derive(Debug, Clone)]
pub struct ProblemChain {
    pub problem: ProblemRecord,
    pub gaps: Vec<GapRecord>,
    pub limitations: Vec<LimitationRecord>,
    pub finding: Option<FindingRecord>,
}

/// A gap, the limitations it cites, and the finding they sit under.
#[derive(Debug, Clone)]
pub struct GapChain {
    pub gap: GapRecord,
    pub limitations: Vec<LimitationRecord>,
    pub finding: Option<FindingRecord>,
}

/// A finding and the claim ids it was synthesised from.
#[derive(Debug, Clone)]
pub struct FindingChain {
    pub finding: FindingRecord,
}

impl MongoRepository {
    /// Find a claim by id, or by an unambiguous prefix of one.
    ///
    /// Claim ids are long enough that nobody types them in full, and an
    /// ambiguous prefix is reported rather than silently resolved to whichever
    /// record happened to be first.
    pub async fn find_claim(&self, id: &str) -> Result<Option<ClaimRecord>> {
        self.find_by_prefix(CLAIMS, id, "claim").await
    }

    /// Resolve an id to the furthest node it names, then load what that node cites.
    ///
    /// A problem is preferred over a gap, a gap over a finding, and a finding
    /// over a claim. An ambiguous prefix is an error in the collection that
    /// matched, rather than a silent fall-through to a later one.
    pub async fn explain(&self, id: &str) -> Result<Option<Explained>> {
        if let Some(experiment) = self.find_by_prefix(EXPERIMENTS, id, "experiment").await? {
            return Ok(Some(Explained::Experiment(
                self.experiment_chain(experiment).await?,
            )));
        }
        if let Some(hypothesis) = self.find_by_prefix(HYPOTHESES, id, "hypothesis").await? {
            return Ok(Some(Explained::Hypothesis(
                self.hypothesis_chain(hypothesis).await?,
            )));
        }
        if let Some(solution) = self.find_by_prefix(SOLUTIONS, id, "solution").await? {
            return Ok(Some(Explained::Solution(
                self.solution_chain(solution).await?,
            )));
        }
        if let Some(problem) = self.find_by_prefix(PROBLEMS, id, "problem").await? {
            return Ok(Some(Explained::Problem(self.problem_chain(problem).await?)));
        }
        if let Some(gap) = self.find_by_prefix(GAPS, id, "gap").await? {
            return Ok(Some(Explained::Gap(self.gap_chain(gap).await?)));
        }
        if let Some(finding) = self.find_by_prefix(FINDINGS, id, "finding").await? {
            return Ok(Some(Explained::Finding(FindingChain { finding })));
        }
        let Some(claim) = self.find_claim(id).await? else {
            return Ok(None);
        };

        let passage = self
            .passages()
            .find_one(doc! { "_id": &claim.passage_id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        let document = self
            .documents
            .find_one(doc! { "_id": &claim.document_id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        let paper = self
            .papers
            .find_one(doc! { "_id": &claim.paper_id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        Ok(Some(Explained::Claim(Explanation {
            claim,
            passage,
            document,
            paper,
        })))
    }

    async fn find_by_prefix<T>(&self, collection: &str, id: &str, noun: &str) -> Result<Option<T>>
    where
        T: DeserializeOwned + Unpin + Send + Sync,
    {
        let records = self.db.collection::<T>(collection);

        if let Some(exact) = records
            .find_one(doc! { "_id": id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            return Ok(Some(exact));
        }

        let pattern = format!("^{}", regex::escape(id));
        let mut matches = Vec::new();
        let mut cursor = records
            .find(doc! { "_id": { "$regex": pattern } })
            .limit(2)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            matches.push(
                cursor
                    .deserialize_current()
                    .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }

        match matches.len() {
            0 => Ok(None),
            1 => Ok(matches.pop()),
            _ => Err(Error::InvalidIdentifier(format!(
                "{id} matches more than one {noun}; use a longer prefix"
            ))),
        }
    }

    async fn experiment_chain(&self, experiment: ExperimentRecord) -> Result<ExperimentChain> {
        let hypothesis = match self.hypothesis_by_id(&experiment.hypothesis_id).await? {
            Some(hypothesis) => Some(self.hypothesis_chain(hypothesis).await?),
            None => None,
        };
        Ok(ExperimentChain {
            experiment,
            hypothesis,
        })
    }

    async fn hypothesis_by_id(&self, id: &str) -> Result<Option<HypothesisRecord>> {
        self.db
            .collection::<HypothesisRecord>(HYPOTHESES)
            .find_one(doc! { "_id": id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))
    }

    async fn hypothesis_chain(&self, hypothesis: HypothesisRecord) -> Result<HypothesisChain> {
        let problem = match self.problem_by_id(&hypothesis.problem_id).await? {
            Some(problem) => Some(self.problem_chain(problem).await?),
            None => None,
        };
        Ok(HypothesisChain {
            hypothesis,
            problem,
        })
    }

    async fn solution_chain(&self, solution: SolutionRecord) -> Result<SolutionChain> {
        let claims = self.records_by_id(CLAIMS, &solution.claim_ids).await?;
        let problem = match self.problem_by_id(&solution.problem_id).await? {
            Some(problem) => Some(self.problem_chain(problem).await?),
            None => None,
        };
        Ok(SolutionChain {
            solution,
            claims,
            problem,
        })
    }

    async fn problem_by_id(&self, id: &str) -> Result<Option<ProblemRecord>> {
        self.db
            .collection::<ProblemRecord>(PROBLEMS)
            .find_one(doc! { "_id": id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))
    }

    async fn problem_chain(&self, problem: ProblemRecord) -> Result<ProblemChain> {
        let gaps = self.gaps_by_id(&problem.gap_ids, &problem.gap_id).await?;
        let finding = self.finding_by_id(&problem.finding_id).await?;
        let mut limitation_ids = Vec::new();
        for gap in &gaps {
            limitation_ids.extend(gap.limitation_ids.iter().cloned());
        }
        let limitations = self.limitations_by_id(&limitation_ids).await?;
        Ok(ProblemChain {
            problem,
            gaps,
            limitations,
            finding,
        })
    }

    async fn gap_chain(&self, gap: GapRecord) -> Result<GapChain> {
        let limitations = self.limitations_by_id(&gap.limitation_ids).await?;
        let finding = self.finding_by_id(&gap.finding_id).await?;
        Ok(GapChain {
            gap,
            limitations,
            finding,
        })
    }

    async fn gaps_by_id(&self, ids: &[String], fallback: &str) -> Result<Vec<GapRecord>> {
        let cited: Vec<String> = if ids.is_empty() {
            vec![fallback.to_string()]
        } else {
            ids.to_vec()
        };
        self.records_by_id(GAPS, &cited).await
    }

    async fn limitations_by_id(&self, ids: &[String]) -> Result<Vec<LimitationRecord>> {
        self.records_by_id(LIMITATIONS, ids).await
    }

    async fn finding_by_id(&self, id: &str) -> Result<Option<FindingRecord>> {
        self.db
            .collection::<FindingRecord>(FINDINGS)
            .find_one(doc! { "_id": id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))
    }

    async fn records_by_id<T>(&self, collection: &str, ids: &[String]) -> Result<Vec<T>>
    where
        T: DeserializeOwned + Unpin + Send + Sync,
    {
        if ids.is_empty() {
            return Ok(Vec::new());
        }
        let mut cursor = self
            .db
            .collection::<T>(collection)
            .find(doc! { "_id": { "$in": ids } })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        let mut records = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            records.push(
                cursor
                    .deserialize_current()
                    .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }
        Ok(records)
    }

    /// Claims for a paper, identified by DOI or by record id.
    pub async fn claims_for(&self, paper: &str, limit: i64) -> Result<Vec<ClaimRecord>> {
        let paper_id = match self.find_by_doi(paper).await? {
            Some(found) => found.id,
            None => paper.to_string(),
        };

        let mut cursor = self
            .claims()
            .find(doc! { "paper_id": paper_id })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut claims = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            claims.push(
                cursor
                    .deserialize_current()
                    .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }
        Ok(claims)
    }

    fn claims(&self) -> Collection<ClaimRecord> {
        self.db.collection(CLAIMS)
    }

    fn passages(&self) -> Collection<PassageRecord> {
        self.db.collection(PASSAGES)
    }
}

/// A judged relationship between two claims from different papers.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RelationRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub claim_a: String,
    pub claim_b: String,
    pub paper_a: String,
    pub paper_b: String,
    pub stance: String,
    pub reasoning: String,
    pub confidence: f64,
    pub similarity: f64,
    pub judged_by: String,
}

/// A relation with both claims and both papers resolved.
#[derive(Debug, Clone)]
pub struct ResolvedRelation {
    pub relation: RelationRecord,
    pub claim_a: Option<ClaimRecord>,
    pub claim_b: Option<ClaimRecord>,
    pub paper_a: Option<PaperDocument>,
    pub paper_b: Option<PaperDocument>,
}

impl MongoRepository {
    /// Relations of a given stance, strongest agreement or disagreement first.
    pub async fn relations(&self, stance: &str, limit: i64) -> Result<Vec<ResolvedRelation>> {
        let filter = if stance == "any" {
            doc! {}
        } else {
            doc! { "stance": stance }
        };

        let mut cursor = self
            .db
            .collection::<RelationRecord>(RELATIONS)
            .find(filter)
            .sort(doc! { "confidence": -1, "similarity": -1 })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut resolved = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            let relation: RelationRecord = cursor
                .deserialize_current()
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

            resolved.push(ResolvedRelation {
                claim_a: self.find_claim(&relation.claim_a).await?,
                claim_b: self.find_claim(&relation.claim_b).await?,
                paper_a: self.find_paper(&relation.paper_a).await?,
                paper_b: self.find_paper(&relation.paper_b).await?,
                relation,
            });
        }

        Ok(resolved)
    }

    async fn find_paper(&self, id: &str) -> Result<Option<PaperDocument>> {
        self.papers
            .find_one(doc! { "_id": id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))
    }
}

/// What several independent papers jointly establish.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FindingRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub statement: String,
    pub scope: Option<String>,
    pub agreement: String,
    pub dissent: Option<String>,
    pub status: String,
    pub derived_from: Vec<String>,
    pub paper_ids: Vec<String>,
    pub papers: i64,
    #[serde(default)]
    pub shared_authors: Vec<String>,
    pub independent: bool,
    pub synthesised_by: String,
}

impl MongoRepository {
    /// Findings, best corroborated first.
    pub async fn findings(&self, limit: i64, independent_only: bool) -> Result<Vec<FindingRecord>> {
        let filter = if independent_only {
            doc! { "independent": true }
        } else {
            doc! {}
        };

        let mut cursor = self
            .db
            .collection::<FindingRecord>(FINDINGS)
            .find(filter)
            .sort(doc! { "papers": -1 })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut findings = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            findings.push(
                cursor
                    .deserialize_current()
                    .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }
        Ok(findings)
    }
}

/// Something the literature has not established.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GapRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub finding_id: String,
    pub statement: String,
    pub would_close_it: Option<String>,
    pub confidence: f64,
    pub status: String,
    #[serde(default)]
    pub limitation_ids: Vec<String>,
    #[serde(default)]
    pub relation_ids: Vec<String>,
    pub identified_by: String,
}

/// A limitation a paper stated about its own work.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LimitationRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub paper_id: String,
    pub statement: String,
    pub quote: String,
}

/// A gap with the finding and limitations it rests on.
#[derive(Debug, Clone)]
pub struct GroundedGap {
    pub gap: GapRecord,
    pub finding: Option<FindingRecord>,
    pub limitations: Vec<LimitationRecord>,
}

impl MongoRepository {
    /// Gaps, most confident first, each with the grounds it cites.
    pub async fn gaps(&self, limit: i64) -> Result<Vec<GroundedGap>> {
        let mut cursor = self
            .db
            .collection::<GapRecord>(GAPS)
            .find(doc! {})
            .sort(doc! { "confidence": -1 })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut gaps = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            let gap: GapRecord = cursor
                .deserialize_current()
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

            let finding = self
                .db
                .collection::<FindingRecord>(FINDINGS)
                .find_one(doc! { "_id": &gap.finding_id })
                .await
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

            let mut limitations = Vec::new();
            let mut limits_cursor = self
                .db
                .collection::<LimitationRecord>(LIMITATIONS)
                .find(doc! { "_id": { "$in": &gap.limitation_ids } })
                .await
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
            while limits_cursor
                .advance()
                .await
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
            {
                limitations.push(
                    limits_cursor
                        .deserialize_current()
                        .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
                );
            }

            gaps.push(GroundedGap {
                gap,
                finding,
                limitations,
            });
        }

        Ok(gaps)
    }
}

/// An unresolved research problem implied by a gap.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProblemRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub gap_id: String,
    pub finding_id: String,
    pub statement: String,
    pub would_address: Option<String>,
    pub status: String,
    #[serde(default)]
    pub gap_ids: Vec<String>,
    pub formulated_by: String,
}

/// A problem with the gaps it cites.
#[derive(Debug, Clone)]
pub struct GroundedProblem {
    pub problem: ProblemRecord,
    pub gaps: Vec<GapRecord>,
}

impl MongoRepository {
    /// Problems, most recently formulated first, each with the gaps it cites.
    pub async fn problems(&self, limit: i64) -> Result<Vec<GroundedProblem>> {
        let mut cursor = self
            .db
            .collection::<ProblemRecord>(PROBLEMS)
            .find(doc! {})
            .sort(doc! { "formulated_at": -1 })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut problems = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            let problem: ProblemRecord = cursor
                .deserialize_current()
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

            let cited = if problem.gap_ids.is_empty() {
                vec![problem.gap_id.clone()]
            } else {
                problem.gap_ids.clone()
            };

            let mut gaps = Vec::new();
            let mut gaps_cursor = self
                .db
                .collection::<GapRecord>(GAPS)
                .find(doc! { "_id": { "$in": cited } })
                .await
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
            while gaps_cursor
                .advance()
                .await
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
            {
                gaps.push(
                    gaps_cursor
                        .deserialize_current()
                        .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
                );
            }

            problems.push(GroundedProblem { problem, gaps });
        }

        Ok(problems)
    }
}

/// A solution the corpus already records for a problem.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SolutionRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub problem_id: String,
    pub statement: String,
    pub unresolved: Option<String>,
    #[serde(default)]
    pub claim_ids: Vec<String>,
    #[serde(default)]
    pub in_corpus: bool,
    pub status: String,
    pub surveyed_by: String,
}

/// A design that would test a hypothesis. It has not been run.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExperimentRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub hypothesis_id: String,
    pub design: String,
    pub expected_outcome: Option<String>,
    pub status: String,
    pub designed_by: String,
}

/// A proposed, falsifiable hypothesis.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HypothesisRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub problem_id: String,
    pub statement: String,
    pub would_falsify: Option<String>,
    pub testable: bool,
    pub status: String,
    pub hypothesised_by: String,
}

/// A solution with the problem it addresses.
#[derive(Debug, Clone)]
pub struct GroundedSolution {
    pub solution: SolutionRecord,
    pub problem: Option<ProblemRecord>,
}

/// A hypothesis with the problem it was proposed for.
#[derive(Debug, Clone)]
pub struct GroundedHypothesis {
    pub hypothesis: HypothesisRecord,
    pub problem: Option<ProblemRecord>,
}

/// An experiment with the hypothesis it would test.
#[derive(Debug, Clone)]
pub struct GroundedExperiment {
    pub experiment: ExperimentRecord,
    pub hypothesis: Option<HypothesisRecord>,
}

impl MongoRepository {
    pub async fn solutions(&self, limit: i64) -> Result<Vec<GroundedSolution>> {
        let records = self
            .recent::<SolutionRecord>(SOLUTIONS, "surveyed_at", limit)
            .await?;
        let mut grounded = Vec::new();
        for solution in records {
            let problem = self.problem_by_id(&solution.problem_id).await?;
            grounded.push(GroundedSolution { solution, problem });
        }
        Ok(grounded)
    }

    pub async fn experiments(&self, limit: i64) -> Result<Vec<GroundedExperiment>> {
        let records = self
            .recent::<ExperimentRecord>(EXPERIMENTS, "designed_at", limit)
            .await?;
        let mut grounded = Vec::new();
        for experiment in records {
            let hypothesis = self.hypothesis_by_id(&experiment.hypothesis_id).await?;
            grounded.push(GroundedExperiment {
                experiment,
                hypothesis,
            });
        }
        Ok(grounded)
    }

    pub async fn hypotheses(&self, limit: i64) -> Result<Vec<GroundedHypothesis>> {
        let records = self
            .recent::<HypothesisRecord>(HYPOTHESES, "hypothesised_at", limit)
            .await?;
        let mut grounded = Vec::new();
        for hypothesis in records {
            let problem = self.problem_by_id(&hypothesis.problem_id).await?;
            grounded.push(GroundedHypothesis {
                hypothesis,
                problem,
            });
        }
        Ok(grounded)
    }

    async fn recent<T>(&self, collection: &str, time_field: &str, limit: i64) -> Result<Vec<T>>
    where
        T: DeserializeOwned + Unpin + Send + Sync,
    {
        let mut cursor = self
            .db
            .collection::<T>(collection)
            .find(doc! {})
            .sort(doc! { time_field: -1 })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        let mut records = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            records.push(
                cursor
                    .deserialize_current()
                    .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }
        Ok(records)
    }
}

/// One stage of an investigation.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StageRecord {
    pub name: String,
    pub status: String,
    pub detail: Option<String>,
}

/// An investigation: a question, the papers found for it, and its progress.
///
/// Stages are recorded as they complete so an interrupted run can be read
/// afterwards. A pipeline that takes half an hour and leaves no trace of where
/// it stopped is not operable.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RunRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub question: String,
    pub status: String,
    #[serde(default)]
    pub paper_ids: Vec<String>,
    #[serde(default)]
    pub stages: Vec<StageRecord>,
}

impl MongoRepository {
    pub async fn create_run(&self, id: &str, question: &str) -> Result<()> {
        self.db
            .collection::<BsonDocument>(RUNS)
            .insert_one(doc! {
                "_id": id,
                "question": question,
                "status": "running",
                "paper_ids": Vec::<String>::new(),
                "stages": Vec::<BsonDocument>::new(),
                "started_at": mongodb::bson::DateTime::now(),
            })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }

    pub async fn record_papers(&self, id: &str, paper_ids: &[String]) -> Result<()> {
        self.db
            .collection::<BsonDocument>(RUNS)
            .update_one(
                doc! { "_id": id },
                doc! { "$set": { "paper_ids": paper_ids } },
            )
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }

    pub async fn record_stage(
        &self,
        id: &str,
        name: &str,
        status: &str,
        detail: Option<&str>,
    ) -> Result<()> {
        self.db
            .collection::<BsonDocument>(RUNS)
            .update_one(
                doc! { "_id": id },
                doc! {
                    "$push": {
                        "stages": {
                            "name": name,
                            "status": status,
                            "detail": detail,
                            "at": mongodb::bson::DateTime::now(),
                        }
                    }
                },
            )
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let event = stage_event(name);
        self.db
            .collection::<BsonDocument>(EVENTS)
            .insert_one(doc! {
                "event": event,
                "research_id": id,
                "stage": name,
                "status": status,
                "detail": detail,
                "timestamp": mongodb::bson::DateTime::now(),
            })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        // Recorded first, announced second, and the announcement cannot fail
        // the stage: a subscriber told about an event it cannot then read in
        // MongoDB is worse than a subscriber told late, and a run that has
        // already done the work must not be abandoned because a notification
        // bus was unreachable.
        crate::bus::publish(event, id, name, status, detail).await;
        Ok(())
    }

    /// Open a paused run again. Finished stages stay on the document.
    pub async fn mark_running(&self, id: &str) -> Result<()> {
        self.db
            .collection::<BsonDocument>(RUNS)
            .update_one(
                doc! { "_id": id },
                doc! {
                    "$set": { "status": "running" },
                    "$unset": { "paused_at": "", "finished_at": "" },
                },
            )
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }

    pub async fn finish_run(&self, id: &str, status: &str) -> Result<()> {
        self.db
            .collection::<BsonDocument>(RUNS)
            .update_one(
                doc! { "_id": id },
                doc! { "$set": { "status": status, "finished_at": mongodb::bson::DateTime::now() } },
            )
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }

    pub async fn find_run(&self, id: &str) -> Result<Option<RunRecord>> {
        self.db
            .collection::<RunRecord>(RUNS)
            .find_one(doc! { "_id": id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))
    }

    /// The rendered report for a run, if one has been generated.
    pub async fn find_report(&self, id: &str) -> Result<Option<String>> {
        let found = self
            .db
            .collection::<BsonDocument>(REPORTS)
            .find_one(doc! { "_id": id })
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        Ok(found.and_then(|d| d.get_str("markdown").ok().map(str::to_string)))
    }
}

/// A paper reference found somewhere, awaiting resolution.
///
/// Connectors decide what a post refers to; they do not resolve or retrieve it.
/// Keeping that split means every source enters the corpus by the same path
/// rather than each growing its own.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LeadRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub source: String,
    pub channel: Option<String>,
    pub kind: String,
    pub reference: String,
    pub title_hint: Option<String>,
    pub status: String,
}

impl MongoRepository {
    /// Leads awaiting resolution, oldest first.
    pub async fn pending_leads(&self, limit: i64) -> Result<Vec<LeadRecord>> {
        let mut cursor = self
            .db
            .collection::<LeadRecord>(LEADS)
            .find(doc! { "status": "pending" })
            .sort(doc! { "posted_at": -1 })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut leads = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            leads.push(
                cursor
                    .deserialize_current()
                    .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }
        Ok(leads)
    }

    /// Record what became of a lead, so a failed one is visible rather than
    /// silently retried forever.
    pub async fn settle_lead(&self, id: &str, status: &str, detail: Option<&str>) -> Result<()> {
        self.db
            .collection::<BsonDocument>(LEADS)
            .update_one(
                doc! { "_id": id },
                doc! { "$set": {
                    "status": status,
                    "detail": detail,
                    "settled_at": mongodb::bson::DateTime::now(),
                }},
            )
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;
        Ok(())
    }
}

/// Map a pipeline stage onto the domain event a subscriber expects.
fn stage_event(stage: &str) -> &'static str {
    match stage {
        "ingest" => "DocumentRetrieved",
        "parse" => "DocumentParsed",
        "extract" => "EvidenceExtracted",
        "methods" => "MethodsExtracted",
        "relate" => "RelatedLiteratureFound",
        "gaps" => "ResearchGapIdentified",
        "problems" => "ProblemsExtracted",
        "hypotheses" => "HypothesesGenerated",
        "experiments" => "ExperimentProposed",
        "report" => "ReportGenerated",
        _ => "StageCompleted",
    }
}

/// A reference one paper makes to another.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CitationRecord {
    #[serde(rename = "_id")]
    pub id: String,
    pub citing_paper_id: String,
    pub identifier: Option<String>,
    pub resolvable: Option<String>,
    pub title: Option<String>,
    pub year: Option<i64>,
    #[serde(default)]
    pub authors: Vec<String>,
    pub cited_paper_id: Option<String>,
}

/// A work the corpus cites but does not hold.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CitedWork {
    #[serde(rename = "_id")]
    pub reference: String,
    pub count: i64,
    pub title: Option<String>,
}

impl MongoRepository {
    /// What a paper cites.
    pub async fn citations_of(&self, paper_id: &str, limit: i64) -> Result<Vec<CitationRecord>> {
        let mut cursor = self
            .db
            .collection::<CitationRecord>(CITATIONS)
            .find(doc! { "citing_paper_id": paper_id })
            .sort(doc! { "position": 1 })
            .limit(limit)
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut citations = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            citations.push(
                cursor
                    .deserialize_current()
                    .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }
        Ok(citations)
    }

    /// The works the corpus most often cites but does not hold.
    ///
    /// A paper several others in a corpus are built on, without the corpus
    /// containing it, is the most valuable thing to ingest next.
    pub async fn most_cited_missing(&self, limit: i64) -> Result<Vec<CitedWork>> {
        let mut cursor = self
            .db
            .collection::<BsonDocument>(CITATIONS)
            .aggregate(vec![
                doc! { "$match": { "cited_paper_id": null, "resolvable": { "$ne": null } } },
                doc! { "$group": {
                    "_id": "$resolvable",
                    "count": { "$sum": 1 },
                    "title": { "$first": "$title" },
                }},
                doc! { "$sort": { "count": -1 } },
                doc! { "$limit": limit },
            ])
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?;

        let mut works = Vec::new();
        while cursor
            .advance()
            .await
            .map_err(|e| Error::Provider(format!("mongodb: {e}")))?
        {
            works.push(
                mongodb::bson::from_document(
                    cursor
                        .deserialize_current()
                        .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
                )
                .map_err(|e| Error::Provider(format!("mongodb: {e}")))?,
            );
        }
        Ok(works)
    }
}

#[cfg(test)]
mod stage_event_tests {
    use super::stage_event;

    #[test]
    fn pipeline_stages_name_a_domain_event() {
        assert_eq!(stage_event("experiments"), "ExperimentProposed");
        assert_eq!(stage_event("methods"), "MethodsExtracted");
        assert_eq!(stage_event("embed"), "StageCompleted");
    }
}
