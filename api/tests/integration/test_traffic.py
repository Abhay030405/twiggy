import time

from sqlalchemy import select

from api.app import traffic
from api.app.db import digest, engine, sessions
from api.tests.integration.test_account import ready


def test_body_limits_and_chat_length(client, user):
    token, _, _ = user()
    headers = {"Authorization": "Bearer " + token}
    assert (
        client.post("/api/chat", headers=headers, json={"text": "a" * 501}).status_code
        == 422
    )
    assert (
        client.post(
            "/mcp", headers=headers, content=iter([b"x" * traffic.MAX_BODY, b"x"])
        ).status_code
        == 413
    )
    with engine.connect() as conn:
        expires = conn.scalar(
            select(sessions.c.expires).where(sessions.c.key == digest(token))
        )
    assert 86300 < expires - time.time() <= 86400


def test_shared_quotas_and_retry_after(client, browser, monkeypatch):
    b = ready(browser())
    tokens = [b("token")["token"] for _ in range(2)]
    traffic.limits.clear()
    monkeypatch.setitem(traffic.QUOTA, "tools", 1)

    def headers(token):
        return {"Authorization": "Bearer " + token}

    assert client.get("/api/cart", headers=headers(tokens[0])).is_success
    refused = client.post("/mcp", headers=headers(tokens[1]), json={})
    assert refused.status_code == 429 and 1 <= int(refused.headers["Retry-After"]) <= 60
    assert browser()("cart", "GET")["lines"] == []
    monkeypatch.setitem(traffic.QUOTA, "messages", 1)
    assert (
        client.post("/api/chat", headers=headers(tokens[0]), json={}).status_code == 422
    )
    assert (
        client.post("/api/chat", headers=headers(tokens[1]), json={}).status_code == 429
    )


def test_creation_quota(client):
    traffic.limits.clear()
    for _ in range(20):
        assert (
            client.post(
                "/api/session", headers={"X-Twiggy": "web"}, json={"city": "unknown"}
            ).status_code
            == 422
        )
    result = client.post("/api/session", headers={"X-Twiggy": "web"}, json={})
    assert result.status_code == 429 and result.headers["Retry-After"]
    traffic.limits.clear()
