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


def test_the_published_event_matches_the_schema_that_declares_it():
    """The link between a definition and a publisher.

    `eurepraxis_schemas.events` declared these shapes while nothing published
    anything, so the two could drift without a word. This fails if the wire
    shape stops matching the declaration.
    """
    import uuid

    from eurepraxis_schemas.events import StageCompleted

    run_id = str(uuid.uuid4())
    doc = document(run_id, "parse", "done", detail="412 passages")
    parsed = StageCompleted.model_validate(doc)

    assert str(parsed.research_id) == run_id
    assert parsed.event == "DocumentParsed"
    assert parsed.stage == "parse"
    assert parsed.detail == "412 passages"


def test_a_run_id_is_a_uuid_the_schema_accepts():
    from eurepraxis_report.runs import new_run_id
    from eurepraxis_schemas.events import StageCompleted

    doc = document(new_run_id(), "report", "done")

    # The declaration was unsatisfiable while ids were timestamps.
    assert StageCompleted.model_validate(doc).event == "ReportGenerated"
