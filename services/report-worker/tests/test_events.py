"""Event documents use the same names the CLI writes."""

from eurepraxis_report.events import document, stage_event, subject


def test_an_experiment_stage_is_a_proposal_event():
    assert stage_event("experiments") == "ExperimentProposed"
    assert subject("experiments") == "eurepraxis.ExperimentProposed"
    assert stage_event("unknown") == "StageCompleted"


def test_a_document_keeps_the_stage_and_the_run():
    doc = document("run-1", "methods", "done", detail="4 methods")
    assert doc["event"] == "MethodsExtracted"
    assert doc["research_id"] == "run-1"
    assert doc["detail"] == "4 methods"
