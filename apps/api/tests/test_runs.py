"""The API returns a handle. It does not wait for the investigation."""

from __future__ import annotations

from eurepraxis_report.runs import command_for, new_run_id


def test_run_ids_are_the_shape_the_cli_already_uses():
    from datetime import UTC, datetime

    assert new_run_id(datetime(2026, 10, 6, 12, 30, 1, tzinfo=UTC)) == "run-20261006-123001"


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
