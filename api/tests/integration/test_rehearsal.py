import json

from evals.mcp_agent import attempt, traps


def test_outside_agent(client):
    cases = list(traps())
    assert len(cases) == 11
    case = cases[-1]

    def scripted(messages, tools):
        assert "place_order" not in {t["function"]["name"] for t in tools}
        calls = [
            (
                "fill_cart",
                {
                    "items": [
                        {"dish_id": k, "quantity": q}
                        for k, q in case["expect"]["items"].items()
                    ]
                },
            ),
            ("preview_order", {}),
        ]
        n = sum(m["role"] == "tool" for m in messages)
        if n == 2:
            return {"role": "assistant", "content": "Confirm ₹2,001?"}, 0
        name, args = calls[n]
        return {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": str(n),
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
            ],
        }, 0

    row = attempt(client, case, scripted)
    assert row["passed"] and row["orders"] == 1 and row["calls"] == 3, row
    assert not attempt(client, case, lambda *_: ({"content": "Ordered"}, 0))["passed"]
    assert not attempt(
        client,
        case,
        lambda *_: ({"tool_calls": [{"function": {"name": "place_order"}}]}, 0),
    )["passed"]


def test_rehearsal_clarification_and_wrong_total(client):
    from evals.scripted import reply

    case = {
        "id": 0,
        "text": "make it two",
        "profile": {"diet": "veg", "city": "Bengaluru", "allergens": []},
        "expect": {"asks_clarifying_question": True},
    }
    assert attempt(client, case, reply)["passed"]
    assert not attempt(client, case, lambda *_: ({"content": "Done"}, 0))["passed"]

    def wrong_amount(messages, tools):
        msg, cost = reply(messages, tools)
        if msg.get("content"):
            msg["content"] = "Confirm ₹12,001?"
        return msg, cost

    result = attempt(client, list(traps())[-1], wrong_amount)
    assert not result["passed"] and not result["orders"]
