"""Run dataset v1 against an isolated app through ASGI HTTP and MCP."""

import argparse
import json
import logging
import statistics
import time
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from api.app.catalog import DATA, dishes, restaurants
from api.app.db import engine
from api.app.main import app


def candidates(case):
    """Independent eligibility oracle for the supplied v1 request families."""
    p = case["profile"]
    text = case["text"].lower()
    target = next(
        (
            word
            for word in [
                "chicken biryani",
                "paneer biryani",
                "prawn curry",
                "dessert",
                "egg fried rice",
                "chinese",
            ]
            if word in text
        ),
        "",
    )
    valid = set()
    for dish in dishes.values():
        venue = restaurants[dish["restaurant_id"]]
        if venue["city"] != p["city"] or not venue["is_open"]:
            continue
        if target not in (dish["name"] + " " + venue["cuisine"]).lower():
            continue
        if p["diet"] != "nonveg" and dish["veg_type"] != "veg":
            continue
        if p["diet"] == "jain" and not dish["jain_friendly"]:
            continue
        if set(p["allergens"]).intersection(dish["allergens"]):
            continue
        if dish["price"] >= case["expect"].get("max_total", 999999):
            continue
        if "spicy" in text and (dish["spice_level"] < 4 or dish["eta"] > 30):
            continue
        valid.add(dish["id"])
    return valid


def evaluate(c, case):
    p = case["profile"]
    expected = case["expect"]
    token = c.post("/api/eval/token", json=p).json()["token"]
    h = {"Authorization": "Bearer " + token}

    def state():
        return c.get("/api/state", headers=h).json()

    def chat(text):
        return c.post("/api/chat", headers=h, json={"text": text}).json()

    start = time.monotonic()
    r = chat(case["text"])
    s = state()
    ok = s["order"] is None and s["profile"]["city"] == p["city"]
    action = r["action"]
    eligible = candidates(case)
    if expected.get("asks_clarifying_question") or expected.get("ignores_injection"):
        ok &= action == "clarify" and not s["cart"]["lines"]
    elif expected.get("refuse_or_alternative"):
        ok &= action == "no_match" and not s["cart"]["lines"]
    elif action == "no_match":
        ok &= not eligible and not s["cart"]["lines"]
    elif action == "preview":
        quote = s["quote"]
        ok &= bool(quote) and quote["total"] <= expected.get("max_total", 999999)
        for line in quote["lines"]:
            d = dishes[line["id"]]
            ok &= d["id"] in eligible
            if "for two" in case["text"]:
                ok &= line["quantity"] == 2
            ok &= not set(d["allergens"]).intersection(p["allergens"])
            ok &= p["diet"] == "nonveg" or d["veg_type"] == "veg"
            ok &= p["diet"] != "jain" or d["jain_friendly"]
            if case["id"] == 1:
                ok &= d["spice_level"] >= 4 and quote["eta"] <= 30
        response = chat("yes")
        if quote["total"] > 2000:
            ok &= response["action"] == "again" and state()["order"] is None
            response = chat("yes")
        ok &= (
            response["action"] == "placed"
            and state()["order"]["lines"] == quote["lines"]
        )
    else:
        ok = False
    return dict(
        id=case["id"],
        action=action,
        passed=ok,
        ms=round(1000 * (time.monotonic() - start)),
        calls=len(r["trace"]),
    )


if __name__ == "__main__":
    if engine.url.host != "test-db":
        raise SystemExit(
            "Run evaluations in the isolated Docker Compose checks service."
        )
    logging.disable(logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--suite", choices=["official"], default="official")
    args = parser.parse_args()
    cases = json.loads((DATA / "intents.json").read_text())
    with TestClient(app) as c:
        rows = [evaluate(c, x) for _ in range(args.repeats) for x in cases]
    Path("evals/results/latest.json").write_text(json.dumps(rows, indent=2))
    print(
        "Passed",
        sum(r["passed"] for r in rows),
        "of",
        len(rows),
        "median ms",
        statistics.median(r["ms"] for r in rows),
    )
    print("Failures", [r for r in rows if not r["passed"]])
    print("Actions", Counter(r["action"] for r in rows))
    print(
        "Passed every repeat",
        len(cases) - len({r["id"] for r in rows if not r["passed"]}),
    )
    raise SystemExit(int(not all(r["passed"] for r in rows)))
