from types import SimpleNamespace

import httpx
import pytest

from app.agents.provider import Patch, complete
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
