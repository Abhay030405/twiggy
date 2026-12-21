import pytest
from fastapi.testclient import TestClient

from api.app.db import engine
from api.app.main import app


@pytest.fixture(scope="session")
def client():
    assert engine.url.host == "test-db", (
        "Use the isolated Docker Compose checks service"
    )
    with TestClient(app) as c:
        yield c


@pytest.fixture
def user(client):
    """Create isolated identities: user(diet="veg") returns (token, call, chat)."""

    def make(**profile):
        response = client.post("/api/eval/token", json=profile)
        assert response.is_success, response.text
        token = response.json()["token"]
        headers = {"Authorization": "Bearer " + token}

        def call(path, method="POST", **body):
            args = {} if method == "GET" else {"json": body}
            return client.request(
                method, "/api/" + path, headers=headers, **args
            ).json()

        def chat(text, **extra):
            return call("chat", text=text, **extra)

        return token, call, chat

    return make
