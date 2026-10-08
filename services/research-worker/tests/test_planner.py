"""The planner is arithmetic, not a model call, so that it can be checked and
overruled. These tests are that check."""

from __future__ import annotations

from eurepraxis_research.planner import Survey, actions, judgement_warning


def names(survey: Survey) -> list[str]:
    return [action.name for action in actions(survey)]


def test_a_quiet_corpus_proposes_nothing():
    assert actions(Survey()) == []


def test_only_stages_with_work_are_proposed():
    assert names(Survey(unindexed=100)) == ["index"]


def test_free_work_outranks_metered_work_of_similar_size():
    # Indexing the whole corpus costs nothing; embedding it costs an API call
    # per claim. At comparable volume the free one goes first.
    plan = names(Survey(unindexed=1000, unembedded=1000))

    assert plan[0] == "index"


def test_a_large_metered_job_still_beats_a_tiny_free_one():
    # The discount orders equals; it does not veto real work.
    plan = names(Survey(unindexed=5, unembedded=20000))

    assert plan[0] == "embed"


def test_the_whole_chain_is_covered():
    survey = Survey(
        unparsed_documents=1,
        unindexed=1,
        unannotated=1,
        unextracted_passages=1,
        unembedded=1,
        uncompared=1,
        supports_unused=1,
        findings_without_gaps=1,
        gaps_without_problems=1,
        problems_without_hypotheses=1,
        hypotheses_without_experiments=1,
        pending_leads=1,
        cited_not_held=1,
    )

    assert len(actions(survey)) == 13


def test_every_action_explains_itself():
    # A planner that cannot say why it chose something cannot be overruled.
    for action in actions(Survey(unembedded=10, unindexed=10, pending_leads=3)):
        assert action.reason
        assert action.command
        assert action.cost in ("free", "cheap", "metered")


def test_an_unjudged_corpus_is_warned_about():
    warning = judgement_warning(Survey(claims=20000))

    assert warning is not None
    assert "judged by a person" in warning


def test_the_warning_stops_once_a_sample_is_judged():
    assert judgement_warning(Survey(judgements=30)) is None


def test_the_warning_is_not_an_action():
    """A person has to judge a sample; the planner cannot do it. Ranking it
    among the actions would imply the system could clear it itself."""
    assert "judge" not in names(Survey(claims=20000, unembedded=5))
