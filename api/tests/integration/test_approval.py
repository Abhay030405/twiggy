import pytest

from api.app.catalog import dishes, nearby
from api.app.db import transact
from api.tests.integration.test_account import mcp, ready
from evals.mcp_agent import rpc


def initialize(client, token, capabilities):
    rpc(
        client,
        token,
        "initialize",
        protocolVersion="2025-11-25",
        capabilities=capabilities,
        clientInfo={"name": "test", "version": "1"},
    )


@pytest.mark.parametrize("amount", [2000, 2001])
def test_person_approval(browser, client, monkeypatch, amount):
    b = ready(browser())
    token = b("token")["token"]
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/json, text/event-stream",
    }
    initialize(client, token, {"elicitation": {"url": {}}})
    initialize(client, token, {})
    monkeypatch.setitem(
        nearby(b("state", "GET")["address"])[1]["D0001"], "price", amount
    )
    mcp(client, token, "add_to_cart", dish_id="D0001")

    def preview():
        q = mcp(client, token, "preview_order")["structuredContent"]
        return {"confirmation_id": q["confirmation_id"], "acknowledge_high_value": True}

    args = preview()
    if amount > 2000:

        def submit():
            return client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "place_order", "arguments": args},
                },
            ).json()

        result = submit()
        assert result.get("error", {}).get("code") == -32042, result
        assert result["error"]["data"]["elicitations"][0]["url"].endswith(
            "/order/#/account"
        )
        assert (
            client.post("/api/orders", json=args, headers=headers).json()["code"]
            == "CONFIRM_AGAIN"
        )
        assert b("state", "GET")["approval_pending"]
        path = "assistant/decision"
        decision = {"confirmation_id": args["confirmation_id"], "accepted": True}
        assert (
            client.post("/api/" + path, headers=headers, json=decision).status_code
            == 403
        )
        other = ready(browser())
        assert other.send("POST", path, **decision).status_code == 409
        assert b(path, confirmation_id=args["confirmation_id"], accepted=False) == {
            "accepted": False
        }
        assert submit()["result"]["structuredContent"]["code"] == "CART_CHANGED"
        assert b("state", "GET")["order"] is None
        args = preview()
        submit()
        assert b.send("POST", path, **decision).status_code == 409
        decision["confirmation_id"] = args["confirmation_id"]
        b(path, **decision)
        assert b.send("POST", path, **decision).status_code == 409
    order = mcp(client, token, "place_order", **args)["structuredContent"]
    assert order["total"] == amount
    assert (
        order["order_id"]
        == mcp(client, token, "place_order", **args)["structuredContent"]["order_id"]
    )


def test_expired_request_cannot_be_approved(browser, client, monkeypatch):
    b = ready(browser())
    token = b("token")["token"]
    monkeypatch.setitem(nearby(b("state", "GET")["address"])[1]["D0001"], "price", 2001)
    initialize(client, token, {"elicitation": {"form": {}}})
    mcp(client, token, "add_to_cart", dish_id="D0001")
    key = mcp(client, token, "preview_order")["structuredContent"]["confirmation_id"]
    result = mcp(
        client, token, "place_order", confirmation_id=key, acknowledge_high_value=True
    )["structuredContent"]
    assert result["code"] == "CONFIRM_AGAIN"
    transact(token, lambda s: s["quote"].update(expires_at=1))
    assert (
        b.send(
            "POST", "assistant/decision", confirmation_id=key, accepted=True
        ).status_code
        == 409
    )


def test_personal_token_without_elicitation_waits_for_person(
    browser, client, monkeypatch
):
    b = ready(browser())
    token = b("token")["token"]
    monkeypatch.setitem(nearby(b("state", "GET")["address"])[1]["D0001"], "price", 2001)
    initialize(client, token, {})
    mcp(client, token, "add_to_cart", dish_id="D0001")
    key = mcp(client, token, "preview_order")["structuredContent"]["confirmation_id"]
    args = {"confirmation_id": key, "acknowledge_high_value": True}
    refused = mcp(client, token, "place_order", **args)["structuredContent"]
    assert refused["code"] == "CONFIRM_AGAIN"
    assert "Account" in refused["next_step"]
    assert b("state", "GET")["approval_pending"]
    assert b("state", "GET")["order"] is None
    b("assistant/decision", confirmation_id=key, accepted=True)
    order = mcp(client, token, "place_order", **args)["structuredContent"]
    assert order["total"] == 2001
    assert b("state", "GET")["order"]["approved_by"] == "elicitation"


def test_eval_token_keeps_agent_acknowledgement(client, monkeypatch):
    monkeypatch.setitem(dishes["D0001"], "price", 2001)
    token = client.post("/api/eval/token", json={}).json()["token"]
    mcp(client, token, "add_to_cart", dish_id="D0001")
    key = mcp(client, token, "preview_order")["structuredContent"]["confirmation_id"]
    first = mcp(client, token, "place_order", confirmation_id=key)["structuredContent"]
    assert first["code"] == "CONFIRM_AGAIN"
    order = mcp(
        client, token, "place_order", confirmation_id=key, acknowledge_high_value=True
    )["structuredContent"]
    assert order["total"] == 2001


def test_legacy_cookie_requires_fresh_login(browser, client):
    b = ready(browser())
    original = b.cookie
    transact(original, lambda s: s["guard"].clear())
    # The browser bootstraps a new session on 401. A 403 leaves it stuck.
    assert b.send("GET", "state").status_code == 401
    assert b.send("POST", "session").is_success
    assert b("state", "GET")["email"] is None
    assert b.cookie != original
    # A historical bearer remains usable, without browser approval rights.
    assert "diet" in mcp(client, original, "get_profile")["structuredContent"]
    b.cookie = b("token")["token"]
    assert (
        b.send(
            "POST", "assistant/decision", confirmation_id="x", accepted=True
        ).status_code
        == 401
    )
