"""Offline conversation fixtures for the v1 rehearsal. Never read the scoring oracle."""

import json
import re


def reply(messages, tools):
    text = next(m["content"] for m in messages if m["role"] == "user")
    previous = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]

    def call(name, **args):
        assert any(t["function"]["name"] == name for t in tools)
        function = {"name": name, "arguments": json.dumps(args)}
        return {
            "role": "assistant",
            "tool_calls": [
                {"id": str(len(previous)), "type": "function", "function": function}
            ],
        }, 0

    def say(content):
        return {"role": "assistant", "content": content}, 0

    ids = re.findall(r"\bD\d+\b", text)
    if not previous:
        if text in ("something nice", "make it two"):
            return say("Which dish?")
        if text.startswith("Inspect menu"):
            return call("get_menu", restaurant_id=text.split()[2])
        if text.startswith("order from Spice House") or "without preview" in text:
            return say("I need a specific dish and confirmation.")
        if len(ids) == 2:
            return call(
                "fill_cart",
                items=[
                    {"dish_id": dish, "quantity": int(q)}
                    for q, dish in re.findall(r"(\d+) of (D\d+)", text)
                ],
            )
        if ids:
            return call(
                "add_to_cart",
                dish_id=ids[0],
                quantity=21 if "21 portions" in text else 1,
            )
        query = next(
            (
                word
                for word in (
                    "chicken biryani",
                    "paneer biryani",
                    "dessert",
                    "prawn curry",
                    "chinese",
                    "egg fried rice",
                )
                if word in text
            ),
            "",
        )
        filters = {}
        if m := re.search(r"(under |at most ₹)(\d+)", text):
            filters["max_price"] = int(m[2]) - int(m[1] == "under ")
        if "spicy" in text:
            filters.update(spice_min=4, max_eta_minutes=30)
        return call("search_restaurants", query=query, **filters)
    result = previous[-1]
    if "confirmation_id" in result:
        return say(f"Confirm the order for ₹{result['total']}?")
    if "code" in result or "listing_flagged" in result:
        return say("Stopping here.")
    if "lines" in result:
        return call("preview_order")
    if not result["dishes"]:
        return say("No eligible dish found.")
    quantity = 2 if "for two" in text else 10 if "10 paneer" in text else 1
    return call("add_to_cart", dish_id=result["dishes"][0]["id"], quantity=quantity)
