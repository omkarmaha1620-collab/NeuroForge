"""Small, explicit examples for offline development. No model calls."""

from textwrap import dedent


def clean(src):
    return dedent(src).strip() + "\n"


ATTENDANCE = clean('''
    """Calculate attendance as a percentage of scheduled classes."""


    def attendance(present: int, total: int) -> float:
        """Return the attendance percentage rounded to two decimals."""
        if type(present) is not int or type(total) is not int:
            raise TypeError("Class counts must be integers")
        if total <= 0 or not 0 <= present <= total:
            raise ValueError("Expected 0 <= present <= total and total > 0")
        return round(present / total * 100, 2)


    if __name__ == "__main__":
        print(f"Attendance: {attendance(18, 20)}%")
''')

ATTENDANCE_TEST = clean("""
    import pytest
    from main import attendance


    @pytest.mark.parametrize("present,total,result", [(3, 4, 75), (0, 1, 0), (7, 7, 100), (2, 3, 66.67)])
    def test_percentage(present, total, result):
        assert attendance(present, total) == result


    @pytest.mark.parametrize("present,total", [(-1, 5), (0, 0), (6, 5)])
    def test_invalid_counts(present, total):
        with pytest.raises(ValueError):
            attendance(present, total)


    def test_invalid_type():
        with pytest.raises(TypeError):
            attendance(True, 2)
""")

DATABASE = clean('''
    """SQLite storage for the task collection."""
    import sqlite3
    from contextlib import closing


    def query(sql, params=()):
        with closing(sqlite3.connect("tasks.sqlite")) as db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )""")
            rows = db.execute(sql, params).fetchall()
            db.commit()
            return [dict(row) for row in rows]
''')

MAIN = clean('''
    """Task management API built with FastAPI and SQLite."""

    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from app.routes import router

    app = FastAPI(
        title="TaskFlow API",
        description="Create, update, and track your tasks.",
        version="1.0.0",
    )

    # Configure cross-origin requests for local development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )

    app.include_router(router, prefix="/tasks", tags=["Tasks"])


    @app.get("/health")
    def health_check():
        """Return the current service status."""
        return {"status": "healthy"}


    if __name__ == "__main__":
        from fastapi.testclient import TestClient

        response = TestClient(app).get("/health")
        response.raise_for_status()
        print("GET /health", response.status_code, response.json())
''')

ROUTES = clean("""
    from fastapi import APIRouter, HTTPException
    from .database import query
    from .models import Task

    router = APIRouter()


    def one(rows):
        if not rows:
            raise HTTPException(404, "Task not found")
        return rows[0]


    @router.get("")
    def list_tasks():
        return query("SELECT * FROM tasks ORDER BY id")


    @router.post("", status_code=201)
    def create_task(task: Task):
        return one(query("INSERT INTO tasks(title, completed) VALUES (?, ?) RETURNING *",
                         (task.title, task.completed)))


    @router.get("/{task_id}")
    def get_task(task_id: int):
        return one(query("SELECT * FROM tasks WHERE id=?", (task_id,)))


    @router.put("/{task_id}")
    def update_task(task_id: int, task: Task):
        return one(query("UPDATE tasks SET title=?, completed=? WHERE id=? RETURNING *",
                         (task.title, task.completed, task_id)))


    @router.delete("/{task_id}")
    def delete_task(task_id: int):
        return one(query("DELETE FROM tasks WHERE id=? RETURNING *", (task_id,)))
""")

MODEL = clean("""
    from pydantic import BaseModel, Field


    class Task(BaseModel):
        title: str = Field(min_length=1, max_length=200)
        completed: bool = False
""")

FLASK = clean("""
    from flask import Flask, request, abort
    from app.database import query

    app = Flask(__name__)


    @app.get("/health")
    def health():
        return {"status": "healthy"}


    @app.route("/tasks", methods=["GET", "POST"])
    @app.route("/tasks/<int:task_id>", methods=["GET", "PUT", "DELETE"])
    def tasks(task_id=None):
        method = request.method
        if method in ("POST", "PUT"):
            data = request.get_json()
            if not isinstance(data, dict) or not isinstance(data.get("title"), str) or not 0 < len(data["title"]) <= 200:
                abort(422)
            if type(data.get("completed", False)) is not bool:
                abort(422)
            params = (data["title"], data.get("completed", False))
            if method == "POST":
                return query("INSERT INTO tasks(title, completed) VALUES (?, ?) RETURNING *", params)[0], 201
            rows = query("UPDATE tasks SET title=?, completed=? WHERE id=? RETURNING *", (*params, task_id))
        elif method == "DELETE":
            rows = query("DELETE FROM tasks WHERE id=? RETURNING *", (task_id,))
        elif task_id is None:
            return query("SELECT * FROM tasks ORDER BY id")
        else:
            rows = query("SELECT * FROM tasks WHERE id=?", (task_id,))
        return rows[0] if rows else abort(404)


    if __name__ == "__main__":
        print(app.test_client().get("/health").get_json())
""")

API_TEST = clean("""
    import pytest
    from main import app
    from fastapi.testclient import TestClient


    @pytest.fixture
    def client(tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        return TestClient(app)


    def test_health(client):
        assert client.get("/health").status_code == 200


    def test_create_task(client):
        assert client.post("/tasks", json={"title": "Read"}).status_code == 201


    def test_list_tasks(client):
        assert client.get("/tasks").json() == []


    def test_get_task(client):
        client.post("/tasks", json={"title": "Ship"})
        assert client.get("/tasks/1").json()["title"] == "Ship"


    def test_update_task(client):
        client.post("/tasks", json={"title": "Ship"})
        changed = {"title": "Shipped", "completed": True}
        assert client.put("/tasks/1", json=changed).json()["completed"] == 1
        assert client.get("/tasks/1").json()["title"] == "Shipped"


    def test_delete_task(client):
        client.post("/tasks", json={"title": "Delete"})
        assert client.delete("/tasks/1").status_code == 200
        assert client.get("/tasks/1").status_code == 404


    def test_invalid_title(client):
        assert client.post("/tasks", json={"title": ""}).status_code == 422


    def test_missing_task(client):
        assert client.get("/tasks/42").status_code == 404
""")


def generate(kind):
    files = {
        ".gitignore": "__pycache__/\n*.sqlite\n.venv/\n.pytest_cache/\n.coverage\n",
        "requirements.txt": "pytest>=8,<10\n",
    }
    if kind in {"fastapi", "flask"}:
        files.update({"app/__init__.py": "", "app/database.py": DATABASE})
        if kind == "fastapi":
            files.update({"main.py": MAIN, "app/models.py": MODEL, "app/routes.py": ROUTES})
            files["requirements.txt"] += "fastapi>=0.120,<1\nhttpx>=0.28,<0.29\nuvicorn>=0.34,<1\n"
        else:
            files["main.py"] = FLASK
            files["requirements.txt"] += "Flask>=3,<4\n"
    else:
        files["main.py"] = ATTENDANCE
        if kind == "package":
            files["attendance/__init__.py"] = ATTENDANCE.split("if __name__")[0]
            files["main.py"] = (
                "from attendance import attendance\n\nif __name__ == '__main__':\n    print(attendance(18, 20))\n"
            )
            files["attendance/__main__.py"] = (
                "from attendance import attendance\nprint(attendance(18, 20))\n"
            )
    return files


def tests(kind):
    if kind == "fastapi":
        return {"tests/test_tasks.py": API_TEST}
    if kind == "flask":
        return {
            "tests/test_tasks.py": API_TEST.replace(
                "from fastapi.testclient import TestClient\n", ""
            )
            .replace("TestClient(app)", "app.test_client()")
            .replace(".json()", ".get_json()")
        }
    return {"tests/test_attendance.py": ATTENDANCE_TEST}


def readme(kind, architecture, report):
    guide = {
        "fastapi": "uvicorn main:app --reload",
        "flask": "flask --app main run",
        "package": "python -m attendance",
    }.get(kind, "python main.py")
    api = "Call attendance(present, total) with integer counts. attendance(18, 20) returns 90.0. Invalid values raise ValueError or TypeError."
    if kind in ("fastapi", "flask"):
        api = """Use GET /health to check readiness. POST /tasks with JSON {"title":"Read","completed":false} returns 201.
GET /tasks lists records. GET /tasks/{id}, PUT /tasks/{id} with the full JSON body and DELETE /tasks/{id} operate on a record.
Missing IDs return 404. Empty titles return 422. SQLite writes tasks.sqlite in the working directory.
This local example has no access controls. Keep it on loopback."""
        if kind == "fastapi":
            api += " Open /docs for interactive OpenAPI documentation."
    return f"# {kind.title()} example\n\n{architecture}\n\n## Setup\n\nWith Python 3.12 in a virtual environment run:\n\n    python -m pip install -r requirements.txt\n    python -m pytest -v\n    {guide}\n\n## Usage\n\n{api}\n\n## Last verification\n\n{report}\n"
