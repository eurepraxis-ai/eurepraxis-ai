// Indexes for the evidence chain. Run with:
// mongosh eurepraxis infrastructure/mongodb/indexes.js

const dbName = "eurepraxis";
const database = db.getSiblingDB(dbName);

database.papers.createIndex({ doi: 1 }, { unique: true, sparse: true });
database.papers.createIndex({ title: 1 });
database.documents.createIndex({ paper_id: 1 });
database.passages.createIndex({ document_id: 1, ordinal: 1 });
database.passages.createIndex({ paper_id: 1 });
database.claims.createIndex({ paper_id: 1 });
database.claims.createIndex({ "provenance.extracted_by": 1 });
database.findings.createIndex({ derived_from: 1 });
database.gaps.createIndex({ finding_id: 1 });
database.gaps.createIndex({ paper_ids: 1 });
database.problems.createIndex({ gap_id: 1 });
database.problems.createIndex({ paper_ids: 1 });
database.solutions.createIndex({ problem_id: 1 });
database.hypotheses.createIndex({ problem_id: 1 });
database.experiments.createIndex({ hypothesis_id: 1 });
database.methods.createIndex({ paper_id: 1 });
database.events.createIndex({ research_id: 1, timestamp: 1 });
database.runs.createIndex({ status: 1 });
database.accounts.createIndex({ email: 1 }, { unique: true });
database.sessions.createIndex({ account_id: 1 });
database.sessions.createIndex({ expires_at: 1 });
database.password_resets.createIndex({ expires_at: 1 });
database.usage.createIndex({ account_id: 1 });
database.reports.createIndex({ research_id: 1 });
database.projections.createIndex({ research_id: 1 });
database.judgements.createIndex({ kind: 1, item_id: 1 });
