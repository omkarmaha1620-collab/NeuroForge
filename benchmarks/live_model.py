"""Verify real model generation in a separate DB; execute generated code only in Docker."""

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    (
        "even-odd",
        "script",
        "Create main.py with is_even(n). Print results for 4 and 7. Add pytest tests for 4, 7, 0 and -2.",
        "from main import is_even\ndef test_independent():\n    assert [is_even(n) for n in (4,7,0,-2)] == [True,False,True,True]\n",
    ),
    (
        "prime",
        "script",
        "Create main.py with is_prime(n). Print results for 7, 10 and 17. Test negative numbers, zero, one, primes and composites.",
        "from main import is_prime\ndef test_independent():\n    assert [is_prime(n) for n in (-3,0,1,2,7,10,17,49)] == [False,False,False,True,True,False,True,False]\n",
    ),
    (
        "calculator",
        "script",
        "Create main.py with add(a,b), subtract(a,b), multiply(a,b), divide(a,b). Division by zero must raise ValueError. Print examples. Generate tests.",
        "import pytest\nfrom main import add,subtract,multiply,divide\ndef test_independent():\n    assert add(-2,5)==3\n    assert subtract(2,5)==-3\n    assert multiply(-2,5)==-10\n    assert divide(7,2)==3.5\n    with pytest.raises(ValueError):\n        divide(1,0)\n",
    ),
    (
        "expenses",
        "script",
        "Create SQLite expense tracker in main.py. Functions init_db(path), add_expense(path, description, amount) returning integer id, list_expenses(path) returning list of dictionaries with id/description/amount, delete_expense(path,id), total_expenses(path). Initialize tables explicitly. Reject negative amounts with ValueError. Print a short example using a temporary database. Generate tests.",
        "import pytest\nfrom main import init_db,add_expense,list_expenses,delete_expense,total_expenses\ndef test_independent(tmp_path):\n    p=str(tmp_path/'expenses.db')\n    init_db(p)\n    i=add_expense(p,'Lunch',12.5)\n    add_expense(p,'Travel',7.5)\n    assert len(list_expenses(p))==2\n    assert total_expenses(p)==20\n    delete_expense(p,i)\n    assert total_expenses(p)==7.5\n    with pytest.raises(ValueError):\n        add_expense(p,'Bad',-1)\n",
    ),
    (
        "flask-tasks",
        "flask",
        "Create main.py with Flask app and SQLite task persistence. GET / serves a simple HTML frontend. JSON API: POST /tasks accepts title and returns id with 201; GET /tasks returns a list; PUT /tasks/<id> updates title with 200; DELETE /tasks/<id> returns 200 or 204. Use app.test_client() for a short example when main.py runs; do not start a server. Include pytest tests.",
        "from main import app\ndef test_independent():\n    c=app.test_client()\n    assert c.get('/').status_code==200\n    r=c.post('/tasks',json={'title':'Independent acceptance'})\n    assert r.status_code==201\n    i=r.get_json()['id']\n    assert any(t['id']==i for t in c.get('/tasks').get_json())\n    assert c.put(f'/tasks/{i}',json={'title':'Updated'}).status_code==200\n    assert c.delete(f'/tasks/{i}').status_code in (200,204)\n    assert not any(t['id']==i for t in c.get('/tasks').get_json())\n",
    ),
]


def verify_case(db, user, case, output, workflow_type):
    from app import db as m
    from app.services import files, runner
    from app.workflows.engine import queue

    name, kind, prompt, acceptance = case
    print(f"\nStarting {name}: real model generation", flush=True)
    project = m.Project(
        owner=user.id,
        name=name,
        kind=kind,
        description=prompt
        + " Include README.md. Use only dependencies available in the trusted runner.",
    )
    db.add(project)
    db.flush()
    run = queue(db, project, "generate", project.description, "model")
    db.expire_all()
    started = time.monotonic()
    result = {"name": name, "status": "failed", "provider": "live", "stages": {}}
    try:
        status, summary = workflow_type(db, run).orchestrate()
        result["workflow_status"] = status
        result["summary"] = summary
        if status != "completed":
            return result
        tree = files.sources(db, project.id)
        if "README.md" not in tree:
            raise ValueError("Generated project has no README.md")
        # Acceptance tests are added only to an isolated execution copy.
        # They are never sent to the model or used to rewrite accepted tests.
        acceptance_tree = {p: s for p, s in tree.items() if not files.test_path(p)}
        acceptance_tree["tests/test_independent.py"] = acceptance
        check = runner.execute(acceptance_tree, "test")
        result["acceptance"] = check
        measured = runner.parse_tests(check["output"])
        if check["exit_code"] != 0 or measured["passed"] < 1:
            raise ValueError(
                "Independent acceptance failed; later projects were not attempted"
            )
        packed = files.archive(tree)
        if files.unpack(packed)[0] != tree:
            raise ValueError("ZIP round-trip failed")
        (output / f"{name}.zip").write_bytes(packed)
        result["status"] = "passed"
    except Exception as exc:  # noqa: BLE001 - CLI boundary must save a failure report
        result["error"] = str(exc)
        cause = exc
        while cause is not None:
            if hasattr(cause, "source") and hasattr(cause, "path"):
                result["rejected_candidate"] = {
                    "path": cause.path,
                    "source": cause.source,
                    "line": getattr(cause, "line", None),
                }
                line = getattr(cause, "line", None)
                if line:
                    for number, content in enumerate(cause.source.splitlines(), 1):
                        if abs(number - line) <= 2:
                            print(f"{number:4} | {content[:240]!a}", flush=True)
                break
            cause = cause.__cause__
        db.rollback()
    finally:
        result["repairs"] = [
            {
                "error": h.error,
                "explanation": h.explanation,
                "diff": h.diff,
                "outcome": h.outcome,
            }
            for h in db.query(m.DebuggingHistory).filter_by(run_id=run.id).all()
        ]
        result["elapsed_seconds"] = round(time.monotonic() - started, 1)
        result["tokens"] = run.tokens
        result["runtime_repairs"] = run.attempts
        result["stages"] = [
            {
                "role": t.role,
                "status": "failed"
                if result["status"] == "failed" and t.status == "running"
                else t.status,
                "detail": t.detail,
            }
            for t in db.query(m.AgentTask).filter_by(run_id=run.id).all()
        ]
        result["execution_logs"] = [
            {"exit_code": e.exit_code, "output": e.output}
            for e in db.query(m.ExecutionLog).filter_by(run_id=run.id).all()
        ]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run five progressive projects; stop on the first failure",
    )
    names = [case[0] for case in CASES]
    parser.add_argument("--start-at", choices=names, default=names[0])
    args = parser.parse_args()
    selected = CASES[names.index(args.start_at) :]
    output = ROOT / "verification" / datetime.now(UTC).strftime("live-%Y%m%d-%H%M%S-%f")
    output.mkdir(parents=True)
    report = {"status": "failed", "results": [], "model_responses": "live, not mocked"}
    with tempfile.TemporaryDirectory(prefix="neuroforge-verification-") as temporary:
        # Set BEFORE importing the app, preserving the user's real database and .env.
        os.environ["DATABASE_URL"] = (
            "sqlite:///" + (Path(temporary) / "verification.db").as_posix()
        )
        os.environ["RUNNER_ENABLED"] = "true"
        sys.path.insert(0, str(ROOT / "backend"))
        from app import db as m
        from app.agents import provider
        from app.config import settings
        from app.services import runner
        from app.workflows.engine import Workflow, initialize

        class ProgressWorkflow(Workflow):
            def step(self, role):
                print(f"  {role}", flush=True)
                return super().step(role)

            def model(self, role, schema, **kwargs):
                print(f"    Waiting for model: {role}", flush=True)
                return super().model(role, schema, **kwargs)

        try:
            report["model"] = settings.model_name
            # Check isolation availability before spending model inference time.
            smoke = runner.execute({"main.py": "print('runner ready')\n"}, "run")
            if smoke["exit_code"] != 0:
                raise ValueError("Docker runner preflight failed")
            report["connection"] = provider.probe()
            m.Base.metadata.create_all(m.engine)
            initialize()
            with m.Session() as db:
                user = m.User(email="verification@example.invalid", guest=False)
                db.add(user)
                db.flush()
                for case in selected if args.all else selected[:1]:
                    result = verify_case(db, user, case, output, ProgressWorkflow)
                    report["results"].append(result)
                    print(f"{case[0]}: {result['status']}", flush=True)
                    if result["status"] != "passed":
                        print(
                            result.get(
                                "error", result.get("summary", "Verification failed")
                            ),
                            flush=True,
                        )
                    (output / "report.json").write_text(
                        json.dumps(report, indent=2), encoding="utf-8"
                    )
                    if result["status"] != "passed":
                        break
                else:
                    report["status"] = "passed"
        except Exception as exc:  # noqa: BLE001 - CLI boundary must save a failure report
            report["error"] = str(exc)
            print(f"Preflight or verification failed: {exc}", flush=True)
        finally:
            m.engine.dispose()
            (output / "report.json").write_text(
                json.dumps(report, indent=2), encoding="utf-8"
            )
            print(f"Report: {output / 'report.json'}", flush=True)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
