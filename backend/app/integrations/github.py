"""User-authorized GitHub App OAuth or a server-managed repository allowlist."""

import re
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from ..auth import authenticated
from ..config import settings
from ..services.files import unpack
from ..services.intelligence import scan

router = APIRouter(prefix="/api/github", tags=["GitHub"])
states = {}
tokens = {}


def credential(user, repo):
    if user.guest:
        raise HTTPException(403, "Register to connect GitHub.")
    if not re.fullmatch(r"[\w-]+/[a-zA-Z0-9_.-]+", repo) or repo.split("/")[1] in {".", ".."}:
        raise ValueError("Use owner/repository.")
    token, expiry = tokens.get(user.id, ("", 0))
    if expiry > time.time():
        return token
    allowed = [r.strip() for r in settings.github_repositories.split(",")]
    if settings.github_token and settings.operator_id == user.id and repo in allowed:
        return settings.github_token
    raise HTTPException(403, "Connect your GitHub App or configure an authorized repository.")


@router.get("/status")
def status(user=Depends(authenticated)):
    return {
        "connected": tokens.get(user.id, ("", 0))[1] > time.time()
        or bool(settings.github_token and settings.operator_id == user.id),
        "oauth": bool(
            settings.github_client_id and settings.github_client_secret and settings.github_callback
        ),
    }


@router.post("/connect")
def connect(user=Depends(authenticated)):
    if user.guest or not status(user)["oauth"]:
        raise HTTPException(
            403, "GitHub App OAuth requires a registered account and server configuration."
        )
    key = secrets.token_urlsafe(32)
    states[user.id] = (key, time.time() + 600)
    return {
        "url": "https://github.com/login/oauth/authorize?"
        + urlencode(
            dict(
                client_id=settings.github_client_id,
                state=key,
                redirect_uri=settings.github_callback,
            )
        )
    }


@router.get("/callback")
def callback(code: str, state: str, user=Depends(authenticated)):
    key, expires = states.pop(user.id, ("", 0))
    if expires <= time.time() or not secrets.compare_digest(key, state):
        raise HTTPException(400, "Invalid or expired OAuth state.")
    response = httpx.post(
        "https://github.com/login/oauth/access_token",
        headers={"Accept": "application/json"},
        json=dict(
            client_id=settings.github_client_id,
            client_secret=settings.github_client_secret,
            code=code,
            redirect_uri=settings.github_callback,
        ),
        timeout=15,
    )
    if not response.is_success or "access_token" not in response.json():
        raise HTTPException(403, "GitHub authorization failed.")
    data = response.json()
    tokens[user.id] = (
        data["access_token"],
        time.time() + min(28800, data.get("expires_in", 28800)),
    )
    return RedirectResponse("/#github")


@router.post("/disconnect")
def disconnect(user=Depends(authenticated)):
    tokens.pop(user.id, None)
    return status(user)


class Repository(BaseModel):
    repository: str = Field(min_length=3, max_length=150)
    approved: bool = False


class GitHub:
    def __init__(self, user, request):
        if not request.approved:
            raise HTTPException(403, "Approve GitHub access first.")
        self.repo = request.repository
        self.headers = {
            "Authorization": "Bearer " + credential(user, self.repo),
            "Accept": "application/vnd.github+json",
        }
        self.url = "https://api.github.com/repos/" + self.repo

    def call(self, path="", data=None):
        response = httpx.request(
            "POST" if data else "GET", self.url + path, headers=self.headers, json=data, timeout=20
        )
        if not response.is_success:
            raise ValueError(
                f"GitHub rejected the operation ({response.status_code}). Check installation permissions and branch state."
            )
        return response.json()

    def head(self):
        branch = self.call()["default_branch"]
        return branch, self.call("/commits/" + branch)["sha"]

    def download(self):
        branch, sha = self.head()
        response = httpx.get(self.url + "/zipball/" + sha, headers=self.headers, timeout=20)
        url = response.headers.get("location", "")
        if not url.startswith("https://codeload.github.com/"):
            raise ValueError("GitHub archive not available.")
        raw = bytearray()
        with httpx.stream("GET", url, timeout=25) as archive:
            archive.raise_for_status()
            for chunk in archive.iter_bytes(65536):
                raw.extend(chunk)
                if len(raw) > 4_000_000:
                    raise ValueError("Repository archive too large.")
        return branch, sha, unpack(bytes(raw), github=True)

    def publish(self, files, base_sha=None):
        if any(f["message"] == "Possible embedded secret" for f in scan(files)):
            raise ValueError("Remove possible secrets before sharing.")
        branch, sha = self.head()
        if base_sha and base_sha != sha:
            raise ValueError("Upstream changed. Re-import before publishing.")
        base = self.call("/git/commits/" + sha)["tree"]["sha"]
        entries = [
            {"path": k, "type": "blob", "mode": "100644", "content": v}
            for k, v in files.items()
            if not k.lower().startswith(".github/")
        ]
        tree = self.call("/git/trees", dict(base_tree=base, tree=entries))["sha"]
        if tree == base:
            raise ValueError("There are no changes to publish.")
        commit = self.call(
            "/git/commits", dict(message="Update project from NeuroForge", tree=tree, parents=[sha])
        )["sha"]
        name = "neuroforge/" + secrets.token_hex(6)
        self.call("/git/refs", dict(ref="refs/heads/" + name, sha=commit))
        pr = self.call(
            "/pulls",
            dict(
                title="Review NeuroForge changes",
                head=name,
                base=branch,
                draft=True,
                body="Review all generated files and run independent checks before merging.",
            ),
        )
        return name, sha, pr["html_url"]
