import os
import tempfile

import pytest
from fastapi.testclient import TestClient

storage = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + storage.name + "/test.sqlite",
    RUNNER_ENABLED="false",
    MODEL_KEY="",
    ALLOW_LOCAL_MODEL="false",
    GITHUB_TOKEN="",
    COOKIE_SECURE="false",
)

from app import db  # noqa: E402
from app.auth import limits  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    db.Base.metadata.drop_all(db.engine)
    db.Base.metadata.create_all(db.engine)
    limits.clear()
    with TestClient(app, headers={"X-NeuroForge": "1"}) as client:
        yield client


@pytest.fixture
def guest(client):
    assert client.post("/api/auth/guest").is_success
    return client
