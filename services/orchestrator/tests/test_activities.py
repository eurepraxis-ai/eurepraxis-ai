"""The planner names commands as a person would type them; the worker has to
run them from wherever it happens to live."""

from __future__ import annotations

import os

from eurepraxis_orchestrator.activities import resolve


def test_python_resolves_to_this_environment_not_whatever_is_on_path():
    # A worker started outside the venv would otherwise run a system Python
    # with none of the workers installed.
    assert resolve(["python", "-m", "eurepraxis_research.embed"])[:3] == [
        "uv",
        "run",
        "python",
    ]


def test_the_interpreter_can_be_named_explicitly(monkeypatch):
    monkeypatch.setenv("EUREPRAXIS_PYTHON", "/usr/bin/python3")

    assert resolve(["python", "-m", "x"])[0] == "/usr/bin/python3"


def test_the_rust_cli_resolves_to_its_build_artefact(monkeypatch, tmp_path):
    built = tmp_path / "target" / "debug"
    built.mkdir(parents=True)
    (built / "eurepraxis").write_text("")
    monkeypatch.setenv("EUREPRAXIS_ROOT", str(tmp_path))
    monkeypatch.setattr("shutil.which", lambda _: None)

    resolved = resolve(["eurepraxis", "leads", "ingest"])

    assert resolved[0].endswith(os.path.join("target", "debug", "eurepraxis"))
    assert resolved[1:] == ["leads", "ingest"]


def test_an_installed_cli_is_preferred_over_the_build_artefact(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: "/usr/local/bin/eurepraxis")

    assert resolve(["eurepraxis", "leads"]) == ["eurepraxis", "leads"]


def test_an_unknown_command_is_left_alone():
    assert resolve(["ls", "-la"]) == ["ls", "-la"]
    assert resolve([]) == []
