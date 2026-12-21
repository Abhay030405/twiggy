import secrets

import pytest
from fastapi.testclient import TestClient

from api.app.db import engine
from api.app.main import app, limits


@pytest.fixture(scope="session")
def client():
    assert engine.url.host == "test-db", (
        "Use the isolated Docker Compose checks service"
    )
    with TestClient(app) as c:
        yield c


HOME = dict(
    city="Bengaluru",
    line="Flat 4, Lake View",
    area="Indiranagar",
    pincode="560038",
    lat=12.9784,
    lng=77.6408,
)


class Browser:
    """One browser with its own cookies, talking to the web endpoints."""

    def __init__(self, client):
        self.client, self.cookie = client, None

    def send(self, method, path, **body):
        self.client.cookies.clear()
        if self.cookie:
            self.client.cookies.set("twiggy", self.cookie)
        args = {} if method == "GET" else {"json": body}
        response = self.client.request(
            method, "/api/" + path, headers={"X-Twiggy": "web"}, **args
        )
        self.cookie = response.cookies.get("twiggy") or self.cookie
        self.client.cookies.clear()
        return response

    def __call__(self, path, method="POST", **body):
        return self.send(method, path, **body).json()

    def join(self, credentials=None):
        """Create an account. Returns what was used, for signing in again."""
        credentials = credentials or dict(
            email=secrets.token_hex(8) + "@example.org", password=secrets.token_hex(16)
        )
        response = self.send("POST", "signup", credentials=credentials, profile={})
        assert response.is_success, response.text
        return credentials


@pytest.fixture
def browser(client):
    """Open separate browsers as guests: a, b = browser(), browser()."""

    def start(**profile):
        b = Browser(client)
        assert b.send("POST", "session", **profile).is_success
        return b

    yield start
    limits.clear()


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
