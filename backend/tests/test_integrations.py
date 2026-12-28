from types import SimpleNamespace

import httpx
import pytest

from app.agents.provider import Patch, complete, probe
from app.config import settings
from app.integrations.github import GitHub, Repository


def test_github_branch_protection(monkeypatch):
    monkeypatch.setattr(settings, "operator_id", "owner")
    monkeypatch.setattr(settings, "github_token", "token")
    monkeypatch.setattr(settings, "github_repositories", "org/test")
    g = GitHub(
        SimpleNamespace(id="owner", guest=False), Repository(repository="org/test", approved=True)
    )
    calls = []

    def stub(path="", data=None):
        calls.append((path, data))
        return {
            "default_branch": "main",
            "sha": "s" + path,
            "tree": {"sha": "base"},
            "html_url": "pr",
        }

    monkeypatch.setattr(g, "call", stub)
    with pytest.raises(ValueError):
        g.publish({"main.py": "print(42)"}, "old")
    branch, sha, url = g.publish({"main.py": "print(42)"})
    assert url == "pr" and branch.startswith("neuroforge/")
    assert calls[-1][1]["draft"] and calls[-1][1]["base"] == "main"
    assert calls[-2][1]["ref"] == "refs/heads/" + branch


def test_structured_provider(monkeypatch):
    monkeypatch.setattr(settings, "allow_local_model", True)

    def stub(*args, **kwargs):
        requested = kwargs["json"]["response_format"]
        assert requested["type"] == "json_schema"
        assert requested["json_schema"]["schema"] == Patch.model_json_schema()
        return httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.test"),
            json={
                "usage": {"total_tokens": 21},
                "choices": [
                    {"message": {"content": '{"files":{"main.py":"pass"},"explanation":"Done"}'}}
                ],
            },
        )

    monkeypatch.setattr(httpx, "post", stub)
    run = SimpleNamespace(tokens=0)
    response = complete(Patch, "coding", {}, run, SimpleNamespace(commit=lambda: None))
    assert run.tokens == 21 and response.files["main.py"] == "pass"
    with pytest.raises(ValueError):
        complete(Patch, "coding", {"data": "x" * 100000}, run, None)


def test_model_probe_and_operator_access(client, monkeypatch):
    monkeypatch.setattr(settings, "model_key", "example-secret")
    seen = []

    def stub(url, **kwargs):
        seen.append((url, kwargs))
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": '{"ok":true}'}}]},
        )

    monkeypatch.setattr(httpx, "post", stub)
    assert client.post("/api/auth/model/test").status_code == 401
    client.post("/api/auth/guest")
    assert client.post("/api/auth/model/test").status_code == 403
    user = client.post(
        "/api/auth/register",
        json={"email": "model@example.com", "password": "valid-password"},
    ).json()
    monkeypatch.setattr(settings, "operator_id", user["id"])
    assert client.post("/api/auth/model/test").json() == {
        "connected": True, "model": settings.model_name
    }
    assert seen[0][1]["headers"]["Authorization"] == "Bearer example-secret"
    assert "example-secret" not in str(seen[0][1]["json"])


def test_model_probe_rejects_invalid_reply(monkeypatch):
    monkeypatch.setattr(settings, "model_key", "test")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": "not json"}}]},
        ),
    )
    with pytest.raises(ValueError, match="valid JSON"):
        probe()


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (401, {}, "MODEL_KEY"),
        (403, {}, "permissions"),
        (404, {}, "MODEL_NAME"),
        (400, {}, "JSON response"),
        (429, {"error": {"code": "insufficient_quota"}}, "billing"),
        (429, {"error": {"code": "rate_limit_exceeded"}}, "rate limit"),
    ],
)
def test_model_probe_explains_provider_status(monkeypatch, status, body, expected):
    monkeypatch.setattr(settings, "model_key", "test")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: httpx.Response(
            status, request=httpx.Request("POST", url), json=body
        ),
    )
    with pytest.raises(ValueError, match=expected):
        probe()
