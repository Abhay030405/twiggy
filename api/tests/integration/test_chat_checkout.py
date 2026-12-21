"""Exercise real FastAPI and MCP adapters against the isolated Compose service."""

import json
from concurrent.futures import ThreadPoolExecutor

import jsonschema
import pytest

from api.app.agent.router import SWAP
from api.app.mcp_server import tools


def test_chat_consent_is_bound_to_preview_and_conversation(user):
    _, call, chat = user()
    opts = dict(web=True, conversation_id="a")
    q = chat("order dosa", **opts)
    assert q["action"] == "preview"
    assert chat("yes", **opts)["action"] == "clarify"
    assert (
        chat("yes", web=True, conversation_id="b", reply_to=q["turn_id"])["action"]
        == "clarify"
    )
    call("previews")
    assert chat("yes", reply_to=q["turn_id"], **opts)["action"] == "clarify"
    assert not call("state", "GET")["order"]
    current = chat("review my bag", **opts)
    edit = chat("yes, but make it two", reply_to=current["turn_id"], **opts)
    assert edit["quote"]["lines"][0]["quantity"] == 2
    assert chat("yes", reply_to=current["turn_id"], **opts)["action"] == "clarify"
    assert chat("no", reply_to=edit["turn_id"], **opts)["action"] == "answer"
    assert not call("state", "GET")["quote"]


def test_two_first_approvals_are_never_a_second_approval(user):
    _, call, chat = user()
    call("cart/items", dish_id="D0001", quantity=7)
    preview = chat("review", web=True)

    def confirm(i):
        return chat("haan", web=True, reply_to=preview["turn_id"], turn_id=str(i))

    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(confirm, [1, 2]))
    assert sorted(r["action"] for r in replies) == ["again", "clarify"]
    assert not call("state", "GET")["order"]
    second = next(r for r in replies if r["action"] == "again")
    args = dict(web=True, reply_to=second["turn_id"], turn_id="third")
    placed = chat("yes", **args)
    assert placed["action"] == "placed" and chat("yes", **args) == placed
    assert len(call("orders", "GET")["orders"]) == 1
    assert "detail" in chat("no", **args)


def test_swap_or_leave_original_cart(user):
    _, call, chat = user()
    cart = call("cart/items", dish_id="D0601", quantity=2)
    q = call("previews")
    args = dict(source_dish_id="D0601", replacement_dish_id="D0602")
    assert (
        call("tools/replace_cart_item", expected_version=cart["version"] - 1, **args)[
            "code"
        ]
        == "CART_CHANGED"
    )
    assert call("state", "GET")["quote"] == q
    r = chat("swap the paneer for something less spicy", web=True)
    line = r["quote"]["lines"][0]
    assert line["quantity"] == 2 and line["spice_level"] < 4
    assert r["quote"]["version"] == cart["version"] + 1
    assert "replace_cart_item" in [step["tool"] for step in r["trace"]]
    assert chat("yes", confirmation_id=q["confirmation_id"])["action"] == "clarify"


@pytest.mark.parametrize(
    "text",
    [
        "actually can you change the paneer to something milder",
        "change it to something less spicy",
        "make the paneer less spicy",
        "make it a bit milder",
        "i want to swap the paneer for something less spicy",
    ],
)
def test_everyday_wording_also_swaps(user, text):
    _, call, chat = user()
    call("cart/items", dish_id="D0601", quantity=2)
    line = chat(text, web=True)["quote"]["lines"][0]
    assert line["quantity"] == 2 and line["spice_level"] < 4


def test_amounts_and_named_dishes_are_not_milder_swaps():
    for text in ("make it two", "make it two less spicy", "change it to a mild dosa"):
        assert not SWAP.search(text)


def test_ambiguous_swap_requires_current_choice(user):
    _, call, chat = user()
    call("cart/items", dish_id="D0601")
    before = call("cart/items", dish_id="D0604")
    r = chat("swap the paneer for something less spicy", web=True)
    assert r["action"] == "clarify" and len(r["choice"]["ids"]) == 2
    assert call("cart", "GET") == before
    changed = call("cart/items", dish_id="D0601")
    answer = chat("the first one", choice_id=r["turn_id"], focus="D0601", web=True)
    assert answer["action"] == "clarify" and call("cart", "GET") == changed


def test_readonly_demo_does_not_edit_or_approve(user):
    _, call, chat = user()
    before = call("cart/items", dish_id="D0601")
    q = call("previews")
    chat("make it two", readonly=True, focus="D0601")
    chat("yes", readonly=True, confirmation_id=q["confirmation_id"])
    assert call("cart", "GET") == before and call("state", "GET")["quote"] == q


def test_stream_frames_and_replay(client, user):
    t, call, _ = user()
    headers = {"Authorization": "Bearer " + t, "Accept": "text/event-stream"}
    payload = dict(web=True, text="order dosa", turn_id="stream-1")

    def frames():
        body = client.post("/api/chat", headers=headers, json=payload).text
        return [
            (part.splitlines()[0][7:], json.loads(part.splitlines()[1][6:]))
            for part in body.strip().split("\n\n")
            if part.startswith("event:")
        ]

    first = frames()
    assert first[0][0] == "tool-start" and first[-1][0] == "final"
    assert [e["seq"] for _, e in first] == list(range(1, len(first) + 1))
    assert any(k == "text-delta" for k, _ in first[:-2])
    assert all("confirmation_id" not in json.dumps(e) for _, e in first[:-1])
    assert [k for k, _ in frames()] == ["final"]
    assert call("cart", "GET")["lines"][0]["quantity"] == 1


def test_mcp_wire_schemas(client, user):
    token, _, _ = user()

    def rpc(method, **params):
        headers = {
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
        }
        return client.post(
            "/mcp",
            json=dict(jsonrpc="2.0", id=1, method=method, params=params),
            headers=headers,
        ).json()["result"]

    schemas = {t["name"]: t["outputSchema"] for t in rpc("tools/list")["tools"]}
    assert schemas.keys() == tools.keys()
    for schema in schemas.values():
        assert schema["type"] == "object"
        jsonschema.Draft202012Validator.check_schema(schema)
        assert not jsonschema.Draft202012Validator(schema).is_valid({})

    def tool(name, **args):
        r = rpc("tools/call", name=name, arguments=args)
        value = r["structuredContent"]
        jsonschema.validate(value, schemas[name])
        assert json.loads(r["content"][0]["text"]) == value
        return value

    for name in (
        "get_profile",
        "get_usual",
        "get_suggestions",
        "view_cart",
        "search_restaurants",
        "clear_cart",
    ):
        tool(name)
    tool("get_menu", restaurant_id="R001")
    tool("get_menu", restaurant_id="missing")
    tool("preview_order")
    tool("place_order", confirmation_id="invalid")
    tool("add_to_cart", dish_id="D0601")
    cart = tool("update_cart_item", dish_id="D0601", quantity=2)
    tool(
        "replace_cart_item",
        source_dish_id="D0601",
        replacement_dish_id="D0602",
        expected_version=cart["version"],
    )
    quote = tool("preview_order")
    order = tool("place_order", confirmation_id=quote["confirmation_id"])
    tool("track_order", order_id=order["order_id"])
    tool("cancel_order", order_id=order["order_id"])
    tool("create_group_order")
