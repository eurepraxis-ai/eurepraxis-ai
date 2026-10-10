"""The API returns a handle. It does not wait for the investigation."""

from __future__ import annotations

from eurepraxis_report.runs import command_for, new_run_id


def test_a_run_id_is_a_uuid():
    import uuid

    generated = new_run_id()

    # Parsed rather than pattern-matched: the point is that the domain events,
    # which declare research_id as a UUID, can actually read it.
    assert uuid.UUID(generated).version == 4
    assert str(uuid.UUID(generated)) == generated


def test_two_runs_in_the_same_second_do_not_collide():
    """The reason this stopped being a timestamp. `run-%Y%m%d-%H%M%S` gave two
    investigations started in the same second the same id, and the second one
    wrote into the first one's run document."""
    assert len({new_run_id() for _ in range(1000)}) == 1000


def test_a_built_binary_is_preferred_over_cargo():
    argv = command_for("sickle cell", 15, binary="/usr/local/bin/eurepraxis")

    assert argv[:3] == ["/usr/local/bin/eurepraxis", "research", "start"]
    assert "--limit" in argv and "15" in argv


def test_the_api_handle_is_passed_through_as_the_run_id():
    argv = command_for("sickle cell", 15, binary="eurepraxis", run_id="run-1")

    assert argv[-2:] == ["--run-id", "run-1"]


def test_resume_passes_the_flag_after_the_run_id():
    argv = command_for("sickle cell", 15, binary="eurepraxis", run_id="run-1", resume=True)

    assert argv[-3:] == ["--run-id", "run-1", "--resume"]


def test_without_a_binary_the_command_is_the_readme_one():
    argv = command_for("sickle cell", 15, binary="")

    assert argv[:5] == ["cargo", "run", "-p", "eurepraxis-cli", "--"]
    assert "sickle cell" in argv
