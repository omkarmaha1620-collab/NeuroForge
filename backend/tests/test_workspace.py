import io
from zipfile import ZipFile, ZipInfo

import pytest

from app.agents import provider
from app.config import settings
from app.services import files, runner

base = "/api/projects"
creds = {"email": "reader@example.org", "password": "a-long-test-phrase"}


def test_auth_and_access(client):
    assert client.get(base).status_code == 401
    assert client.post("/api/auth/register", json=creds).is_success
    assert client.post("/api/auth/register", json=creds).status_code == 409
    p = client.post(base, json={"name": "Private"}).json()
    url = base + "/" + p["id"]
    assert client.get(url).is_success
    assert client.post("/api/auth/logout").is_success
    client.post("/api/auth/guest")
    assert client.get(url).status_code == 404
    assert client.get(url + "/export").status_code == 404
    assert (
        client.post("/api/auth/login", json=creds | {"password": "wrong-password"}).status_code
        == 401
    )
    assert client.post("/api/auth/login", json=creds).is_success
    assert client.get(url).is_success
    assert client.request("DELETE", url, json={"revision": 0, "approved": False}).status_code == 403
    assert client.request("DELETE", url, json={"revision": 0, "approved": True}).is_success


def test_guest_upgrade(guest):
    current = guest.get("/api/auth/me").json()
    old = guest.cookies.get("nf")
    user = guest.post("/api/auth/register", json=creds).json()
    assert user["id"] == current["id"] and not user["guest"]
    guest.cookies.clear()
    guest.cookies.set("nf", old)
    assert guest.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize(
    "name",
    [
        "../escape.py",
        "/abs.py",
        "c:/a.py",
        "a\\b.py",
        "AUX.txt",
        "a/../c.py",
        "a//b.py",
        ".git/config",
        "a/.env",
        "a/./b.py",
        "bad\0.py",
        "CON.py",
        "x.py ",
        "bad.exe",
    ],
)
def test_bad_paths(name):
    with pytest.raises(ValueError):
        files.validate({name: ""})


def test_archive_links_and_size():
    buf = io.BytesIO()
    link = ZipInfo("main.py")
    link.external_attr = 0o120777 << 16
    with ZipFile(buf, "w") as z:
        z.writestr(link, "/etc/hosts")
    with pytest.raises(ValueError):
        files.unpack(buf.getvalue())
    with pytest.raises(ValueError):
        files.archive({"x.py": "a" * 200001})


def test_versions_search_and_security(guest):
    p = guest.post(base + "/sample").json()
    url = base + "/" + p["id"]
    assert guest.get(url + "/search?q=create%20task").json()[0]["score"] > 0
    payload = {"revision": 1, "path": "main.py", "content": "eval(user_input)", "approved": False}
    assert guest.put(url + "/files", json=payload).status_code == 403
    payload["approved"] = True
    assert (
        guest.put(url + "/files", json=payload | {"path": "tests/test_tasks.py"}).status_code == 422
    )
    assert guest.put(url + "/files", json=payload).is_success
    assert guest.put(url + "/files", json=payload).status_code == 409
    assert (
        guest.post(url + "/workflows", json={"action": "security", "revision": 2}).status_code
        == 202
    )
    assert guest.get(url).json()["findings"][0]["severity"] == "high"
    assert "eval" in guest.get(url + "/versions/1").json()["diff"]
    assert guest.post(
        url + "/versions/1/rollback", json={"approved": True, "revision": 2}
    ).is_success
    result = guest.get(url).json()
    assert result["revision"] == 3 and "eval(" not in result["files"]["main.py"]
    assert guest.get(url + "/export").content[:2] == b"PK"


def test_disabled_runner_keeps_source(guest):
    uid = guest.post(base, json={"name": "A", "description": "attendance"}).json()["id"]
    url = base + "/" + uid
    assert guest.post(url + "/workflows", json={"revision": 0, "action": "generate"}).is_success
    d = guest.get(url).json()
    assert d["runs"][0]["status"] == "failed" and "disabled" in d["runs"][0]["summary"]
    assert "attendance" in d["files"]["main.py"]
    assert any(t["status"] == "failed" for t in d["runs"][0]["tasks"])
    assert "failed" in guest.get(url + "/events").text


def test_repair_and_regression(guest, monkeypatch):
    def fake(tree, cmd, *args):
        bad = cmd == "test" and "a - b" in tree["main.py"]
        output = (
            "AssertionError: wrong"
            if bad
            else "tests/test_unit.py::test_sum PASSED [100%]\nTOTAL 9 0 100%"
        )
        return {"exit_code": int(bad), "output": output, "elapsed_ms": 1}

    monkeypatch.setattr(runner, "execute", fake)
    source = {
        "main.py": "def add(a,b):\n    return a - b\n",
        "tests/test_unit.py": "from main import add\ndef test_sum(): assert add(1,2)==3",
    }
    uid = guest.post(base + "/import", files={"file": ("bug.zip", files.archive(source))}).json()[
        "id"
    ]
    url = base + "/" + uid
    assert (
        guest.post(url + "/workflows", json={"revision": 1, "action": "debug"}).status_code == 403
    )
    guest.post(url + "/workflows", json={"revision": 1, "action": "debug", "approved": True})
    project = guest.get(url).json()
    run = project["runs"][0]
    assert run["status"] == "completed" and run["attempts"] == 1
    assert run["repairs"][0]["outcome"] == "passed"
    assert project["files"]["tests/test_unit.py"] == source["tests/test_unit.py"]
    assert len(run["tests"]) == 2 and len(project["versions"]) == 2


def test_patch_limits():
    for changes in [
        {"../x.py": "a"},
        {"tests/test_a.py": "pass"},
        {"a.py": "x = "},
        {"main.py": "x=1"},
    ]:
        with pytest.raises(ValueError):
            provider.apply(
                {"main.py": "x=1"}, provider.Patch(files=changes, explanation="fix"), "repair"
            )
    with pytest.raises(ValueError):
        provider.Patch.model_validate({"files": {"x": "p"}, "shell": "foo", "explanation": "bad"})


def test_closed_runner():
    with pytest.raises(ValueError):
        runner.execute({"main.py": ""}, "shell")
    with pytest.raises(ValueError):
        runner.execute({"main.py": ""}, "run")
    args = runner.arguments("name", True)
    assert all(
        x in args
        for x in [
            "--cap-drop=ALL",
            "--network=none",
            "--read-only",
            "--memory=512m",
            "--cpus=1",
            "--pids-limit=32",
        ]
    )
    assert not any("docker.sock" in v for v in args)


def test_access_denials(guest):
    assert (
        guest.post(
            base + "/github", json={"repository": "owner/test", "approved": True}
        ).status_code
        == 403
    )
    uid = guest.post(base, json={"name": "model"}).json()["id"]
    assert (
        guest.post(
            base + "/" + uid + "/workflows",
            json={"revision": 0, "action": "generate", "provider": "model", "approved": True},
        ).status_code
        == 403
    )
    assert not settings.runner_enabled


def test_queued_cancellation_and_busy_lock(guest, monkeypatch):
    from app.workflows.engine import perform

    monkeypatch.setattr(settings, "external_worker", True)
    uid = guest.post(base + "/sample").json()["id"]
    url = base + "/" + uid
    start = {"revision": 1, "action": "test"}
    rid = guest.post(url + "/workflows", json=start).json()["id"]
    assert guest.post(url + "/workflows", json=start).status_code == 409
    assert guest.post(url + "/cancel").is_success
    perform(rid)
    assert guest.get(url + "/runs/" + rid).json()["status"] == "cancelled"
    assert guest.get(url).json()["active"] is None


def test_recovery(guest, monkeypatch):
    from app.workflows.engine import initialize

    monkeypatch.setattr(settings, "external_worker", True)
    uid = guest.post(base + "/sample").json()["id"]
    url = base + "/" + uid
    rid = guest.post(url + "/workflows", json={"revision": 1, "action": "run"}).json()["id"]
    initialize(recover_queued=False)
    assert guest.get(url).json()["active"] == rid
    initialize()
    assert guest.get(url + "/runs/" + rid).json()["status"] == "interrupted"
    assert guest.get(url).json()["active"] is None


def test_preview_input_channel(guest, monkeypatch):
    from app.workflows.engine import perform

    monkeypatch.setattr(settings, "external_worker", True)
    pid = guest.post(base + "/sample").json()["id"]
    url = base + "/" + pid
    args = {"action": "run", "revision": 1}
    assert guest.post(url + "/workflows", json=args | {"attendance": [9, 0]}).status_code == 422
    assert (
        guest.post(url + "/workflows", json=args | {"action": "test", "stdin": "oops"}).status_code
        == 422
    )
    rid = guest.post(url + "/workflows", json=args | {"interactive": True}).json()["id"]
    endpoint = url + "/runs/" + rid + "/input"
    assert guest.post(endpoint, json={"text": "Ada"}).is_success
    assert guest.post(endpoint, json={"text": "extra"}).status_code == 409

    def execute(*args, **options):
        assert options["stdin"] == "Ada\n"
        return dict(output="Hello Ada", exit_code=0, elapsed_ms=1)

    monkeypatch.setattr(runner, "execute", execute)
    perform(rid)
    assert guest.get(url + "/runs/" + rid).json()["status"] == "completed"
    assert guest.post(endpoint, json={"text": "extra"}).status_code == 409
