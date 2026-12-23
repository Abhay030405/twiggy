import pytest

from api.tests.integration.test_account import mcp, ready


@pytest.mark.parametrize("scope", ["read", "cart", "order"])
def test_scoped_access_and_revocation(client, browser, scope):
    b = ready(browser())
    token = b("token", name="Lunch", scope=scope)["token"]
    headers = {"Authorization": "Bearer " + token}

    def call(name, **args):
        return mcp(client, token, name, **args)["structuredContent"]

    assert call("get_profile")["city"] == "Bengaluru"
    added = call("add_to_cart", dish_id="D0001")
    if scope == "read":
        assert added["code"] == "SCOPE_REQUIRED"
        assert (
            client.post(
                "/api/cart/items", headers=headers, json={"dish_id": "D0001"}
            ).json()["code"]
            == "SCOPE_REQUIRED"
        )
        assert not b("state", "GET")["cart"]["lines"]
    else:
        assert added["total"] > 0
    if scope != "order":
        for name, args in [
            ("place_order", {"confirmation_id": "x"}),
            ("cancel_order", {"order_id": "x"}),
            ("create_group_order", {}),
        ]:
            assert call(name, **args)["code"] == "SCOPE_REQUIRED"
        assert (
            client.post(
                "/api/chat", headers=headers, json={"text": "order dosa"}
            ).status_code
            == 403
        )
    else:
        key = call("preview_order")["confirmation_id"]
        assert call("place_order", confirmation_id=key)["order_id"]
    path = "assistant/tokens"
    assert client.get("/api/" + path, headers=headers).status_code == 403
    [item] = b(path, "GET")["assistants"]
    assert item["name"] == "Lunch" and item["scope"] == scope and item["last_used"]
    remove = path + "/" + item["id"]
    assert browser().send("DELETE", remove).status_code == 404
    assert b(remove, "DELETE")["revoked"]
    assert client.get("/api/state", headers=headers).status_code == 401
    assert client.post("/mcp", headers=headers, json={}).status_code == 401
    assert b(path, "GET")["assistants"] == []
