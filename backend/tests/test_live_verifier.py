"""Verifier bookkeeping tests; these do not claim live model generation."""

import importlib.util
from pathlib import Path

import pytest

from app import db as m
from app.services import files, runner

spec = importlib.util.spec_from_file_location(
    "live_verifier", Path(__file__).resolve().parents[2] / "benchmarks/live_model.py"
)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


@pytest.mark.parametrize(
    "workflow_status,exit_code,passed,expected",
    [
        ("failed", 0, 1, "failed"),
        ("completed", 1, 0, "failed"),
        ("completed", 0, 0, "failed"),
        ("completed", 0, 1, "passed"),
    ],
)
def test_verifier_requires_workflow_and_independent_acceptance(
    client, monkeypatch, tmp_path, workflow_status, exit_code, passed, expected
):
    tree = {
        "main.py": "print(True)\n",
        "README.md": "Instructions",
        "tests/test_generated.py": "assert True\n",
    }
    monkeypatch.setattr(files, "sources", lambda *a: tree)
    executed = []

    def execute(source, action):
        executed.append(source)
        return {"exit_code": exit_code, "output": "measured"}

    monkeypatch.setattr(runner, "execute", execute)
    monkeypatch.setattr(runner, "parse_tests", lambda _: {"passed": passed})

    class Workflow:
        def __init__(self, *args):
            pass

        def orchestrate(self):
            return workflow_status, "Result"

    with m.Session() as db:
        user = m.User(email="live-test@example.invalid", guest=False)
        db.add(user)
        db.flush()
        result = verifier.verify_case(db, user, verifier.CASES[0], tmp_path, Workflow)
    assert result["status"] == expected
    assert (tmp_path / "even-odd.zip").exists() == (expected == "passed")
    if workflow_status == "failed":
        assert not executed
    else:
        assert "tests/test_generated.py" not in executed[0]
        assert "tests/test_independent.py" in executed[0]
        assert "tests/test_independent.py" not in tree
