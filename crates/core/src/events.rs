//! Domain events. A research investigation is a workflow, not a function —
//! workers subscribe to these rather than being called directly.
//! See docs/DOMAIN-MODEL.md §7.

use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "event")]
pub enum ResearchEvent {
    PaperReceived {
        research_id: Uuid,
        reference: String,
    },
    PaperResolved {
        research_id: Uuid,
        paper_id: Uuid,
    },
    DocumentRetrieved {
        research_id: Uuid,
        document_id: Uuid,
    },
    DocumentParsed {
        research_id: Uuid,
        document_id: Uuid,
        passages: u32,
    },
    EvidenceExtracted {
        research_id: Uuid,
        evidence_ids: Vec<Uuid>,
    },
    MethodsExtracted {
        research_id: Uuid,
        method_ids: Vec<Uuid>,
    },
    RelatedLiteratureFound {
        research_id: Uuid,
        paper_ids: Vec<Uuid>,
    },
    ResearchGapIdentified {
        research_id: Uuid,
        gap_id: Uuid,
        source_ids: Vec<Uuid>,
    },
    ProblemsExtracted {
        research_id: Uuid,
        problem_ids: Vec<Uuid>,
    },
    HypothesesGenerated {
        research_id: Uuid,
        hypothesis_ids: Vec<Uuid>,
    },
    ExperimentProposed {
        research_id: Uuid,
        experiment_id: Uuid,
    },
    ReportGenerated {
        research_id: Uuid,
        report_id: Uuid,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Envelope {
    pub timestamp: DateTime<Utc>,
    #[serde(flatten)]
    pub event: ResearchEvent,
}

impl Envelope {
    pub fn now(event: ResearchEvent) -> Self {
        Self {
            timestamp: Utc::now(),
            event,
        }
    }
}
