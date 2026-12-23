import hashlib
import json

from evals.mcp_agent import rpc


def test_discovery(client, user):
    token, _, _ = user()
    info = rpc(
        client,
        token,
        "initialize",
        protocolVersion="2025-11-25",
        capabilities={},
        clientInfo={"name": "test", "version": "1"},
    )
    tools = rpc(client, token, "tools/list")["tools"]
    for t in tools:
        assert t["title"] and t["description"]
        assert not t["annotations"]["openWorldHint"]

    def call(name, **args):
        return rpc(client, token, "tools/call", name=name, arguments=args)

    result = call("preview_order")
    assert result["message"] and "add_to_cart" in result["next_step"]
    menu = call("get_menu", restaurant_id="R001", response_format="concise")
    assert menu["listing_text"] == f"<listing>{menu['description']}</listing>"
    assert all(d["safe_for_you"] for d in menu["dishes"])
    snapshot = json.dumps(
        [info["instructions"], sorted(tools, key=lambda t: t["name"])], sort_keys=True
    )
    assert (
        hashlib.sha256(snapshot.encode()).hexdigest()
        == "97ddbe1529f616aca06b9a7d114c2d6232eb2c432b4401a430d2505d4a049b28"
    )
