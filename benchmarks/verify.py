"""Run from the repository root. Requires the trusted local Docker image."""

import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
temp = tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL=f"sqlite:///{temp.name}/eval.db", RUNNER_ENABLED="true")
from fastapi.testclient import TestClient
from app.api import SAMPLE
from app.db import Base, engine
from app.main import app
from app.services.files import archive
from app.services.runner import execute, parse_tests
from app.agents.templates import generate, tests

Base.metadata.create_all(engine)
folder = root / "generated_projects"
folder.mkdir(exist_ok=True)
headers = {"X-NeuroForge": "1"}
fault = {
    "main.py": "def add(a, b):\n    return a - b\n\nif __name__ == '__main__':\n    print(add(3, 2))\n",
    "tests/test_math.py": "from main import add\n\ndef test_add():\n    assert add(4, 3) == 7\n",
}
cases = [
    (
        "script",
        "Calculate attendance percentages and reject invalid inputs.",
        """
from main import attendance
import pytest
def test_acceptance():
    assert attendance(4, 9)==44.44
    assert attendance(5, 5)==100
    for bad in [(2,1), (0,0), (-2,5)]:
        with pytest.raises(ValueError):
            attendance(*bad)
""",
    ),
    (
        "import",
        "Correct the addition bug without changing the regression test.",
        """
from main import add
def test_acceptance():
    assert add(-4, 3)==-1 and add(1, 5)==6
""",
    ),
    (
        "fastapi",
        "Build a task management API with FastAPI and SQLite. Include CRUD endpoints and unit tests.",
        """
from main import app
from fastapi.testclient import TestClient
def test_acceptance():
    api=TestClient(app)
    data={"title":"Plan"}
    res=api.post("/tasks",json=data)
    assert res.status_code==201
    path="/tasks/"+str(res.json()["id"])
    assert api.get(path).json()["title"]=="Plan"
    assert api.put(path,json={"title":"Done"}).status_code==200
    assert api.get("/tasks").json()[0]["title"]=="Done"
    assert api.delete(path).status_code==200
    assert api.get(path).status_code==404
    assert api.post("/tasks",json={}).status_code==422
""",
    ),
]


def request(client, path, **kwargs):
    res = client.post("/api/" + path, **kwargs)
    assert res.is_success, res.text
    return res.json()


def verify(client, kind, prompt, accept):
    start = time.monotonic()
    if kind == "import":
        p = request(client, "projects/import", files={"file": ("addition.zip", archive(fault))})
    else:
        p = request(client, "projects", json={"name": kind, "kind": kind, "description": prompt})
    url = "projects/" + p["id"]
    request(
        client,
        url + "/workflows",
        json={
            "action": "debug" if kind == "import" else "generate",
            "prompt": prompt,
            "revision": p["revision"],
            "approved": True,
        },
    )
    project = client.get("/api/" + url).json()
    run = project["runs"][0]
    print(kind, run["status"], run["summary"], flush=True)
    assert run["status"] == "completed", run["logs"]
    elapsed = time.monotonic() - start
    data = client.get("/api/" + url + "/export").content
    (folder / (kind + ".zip")).write_bytes(data)
    with ZipFile(io.BytesIO(data)) as package:
        sources = {name: package.read(name).decode() for name in package.namelist()}
    assert sources == project["files"]
    if kind == "import":
        assert run["attempts"] == 1 and run["repairs"][0]["outcome"] == "passed"
        assert run["tests"][0]["failed"] == 1
        assert sources["tests/test_math.py"] == fault["tests/test_math.py"]
    else:
        assert "README.md" in sources
    if kind == "fastapi":
        sample = {
            "files": sources,
            "run": {
                k: run[k]
                for k in (
                    "prompt",
                    "summary",
                    "status",
                    "progress",
                    "tasks",
                    "logs",
                    "tests",
                    "plans",
                    "requirements",
                )
            },
        }
        for rows in [sample["run"][k] for k in ("tasks", "logs", "tests", "plans", "requirements")]:
            for item in rows:
                for key in ("id", "run_id", "created"):
                    item.pop(key, None)
        SAMPLE.write_text(json.dumps(sample, indent=2) + "\n", encoding="utf-8")
    check = {"tests/test_independent.py": accept}
    result = execute(sources | check, "test")
    assert result["exit_code"] == 0 and "test_acceptance PASSED" in result["output"], result
    # Single-pass baseline has the same example generator, with no repair stage.
    baseline_start = time.monotonic()
    baseline = execute(
        (fault if kind == "import" else generate(kind) | tests(kind)) | check, "test"
    )
    assert parse_tests(baseline["output"])["cases"], baseline
    return dict(
        task=kind,
        first_pass=not run["attempts"],
        completed=True,
        repair_attempts=run["attempts"],
        coverage=run["tests"][-1]["coverage"],
        passed=run["tests"][-1]["passed"],
        seconds=round(elapsed, 2),
        independent_passed=True,
        tokens=run["tokens"],
        single_pass_success=baseline["exit_code"] == 0,
        baseline_test_seconds=round(time.monotonic() - baseline_start, 2),
    )


if __name__ == "__main__":
    with TestClient(app, headers=headers) as client:
        request(client, "auth/guest")
        results = [verify(client, *case) for case in cases]
    print(results)
    (root / "benchmarks/results.json").write_text(json.dumps(results, indent=2) + "\n")
