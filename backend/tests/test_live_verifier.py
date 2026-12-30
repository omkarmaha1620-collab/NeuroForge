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


def test_fresh_verifier_database_initializes_agents_and_preserves_failure(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker

    from app.workflows.engine import Workflow, initialize

    engine = create_engine("sqlite:///" + str(tmp_path / "fresh.db"))

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    monkeypatch.setattr(m, "Session", sessionmaker(engine, expire_on_commit=False))
    m.Base.metadata.create_all(engine)
    initialize()

    class FirstStep(Workflow):
        def requirements(self):
            raise ValueError("Expected model failure after task creation")

    with m.Session() as db:
        user = m.User(email="fresh@example.invalid", guest=False)
        db.add(user)
        db.flush()
        result = verifier.verify_case(db, user, verifier.CASES[0], tmp_path, FirstStep)
        assert result["error"] == "Expected model failure after task creation"
        assert result["stages"][0]["role"] == "Requirements"
        assert db.query(m.Agent).filter_by(role="Requirements").count() == 1
    engine.dispose()


def test_failed_flush_is_rolled_back_before_report(client, tmp_path):
    class BadTask:
        def __init__(self, db, run):
            self.db, self.run = db, run

        def orchestrate(self):
            self.db.add(m.AgentTask(role="Missing agent", run_id=self.run.id, status="running"))
            self.db.flush()

    with m.Session() as db:
        user = m.User(email="flush@example.invalid", guest=False)
        db.add(user)
        db.flush()
        result = verifier.verify_case(db, user, verifier.CASES[0], tmp_path, BadTask)
        assert "FOREIGN KEY constraint failed" in result["error"]
        assert "rolled back due to a previous exception" not in result["error"]
        assert result["status"] == "failed"
        assert db.is_active
