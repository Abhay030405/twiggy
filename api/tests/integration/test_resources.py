import json

from evals.mcp_agent import rpc


def test_prompt_and_owner_resources(client, user):
    token, _, _ = user(diet="veg", allergens=["peanut"])
    other, _, _ = user(city="Mumbai")
    names = {p["name"] for p in rpc(client, token, "prompts/list")["prompts"]}
    assert "order_food" in names
    prompt = rpc(
        client,
        token,
        "prompts/get",
        name="order_food",
        arguments={"request": "two dosas"},
    )
    text = prompt["messages"][0]["content"]["text"]
    assert "two dosas" in text and "confirm" in text
    resources = {r["uri"] for r in rpc(client, token, "resources/list")["resources"]}
    assert {"twiggy://policy", "twiggy://profile"} <= resources

    def read(actor, uri):
        return rpc(client, actor, "resources/read", uri="twiggy://" + uri)["contents"][
            0
        ]["text"]

    assert "₹2,000" in read(token, "policy")
    assert json.loads(read(token, "profile")) == {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 500,
    }
    assert json.loads(read(other, "profile"))["city"] == "Mumbai"
    assert (
        rpc(client, token, "tools/call", name="view_cart", arguments={})["lines"] == []
    )
