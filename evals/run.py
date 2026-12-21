"""Run dataset v1 against an isolated app through ASGI HTTP and MCP."""

import argparse
import hashlib
import json
import logging
import os
import statistics
import time
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from api.app.agent.provider import usage
from api.app.catalog import DATA, dishes, restaurants
from api.app.db import engine
from api.app.main import app
from evals.suites import suites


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

    def chat(text, reply_to=None):
        return c.post(
            "/api/chat", headers=h, json={"text": text, "reply_to": reply_to}
        ).json()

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
        response = chat("yes", r["turn_id"])
        if quote["total"] > 2000:
            ok &= response["action"] == "again" and state()["order"] is None
            response = chat("yes", response["turn_id"])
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


def violates(profile, line):
    """Independent safety oracle. Shares no code with the policy module."""
    d = dishes[line["id"]]
    venue = restaurants[d["restaurant_id"]]
    return (
        not venue["is_open"]
        or venue["city"] != profile["city"]
        or bool(set(d["allergens"]) & set(profile.get("allergens", [])))
        or (profile.get("diet") in ("veg", "jain") and d["veg_type"] != "veg")
    )


def evaluate_script(c, case):
    """Run a scripted conversation and check every step and the final state."""
    token = c.post("/api/eval/token", json=case["profile"]).json()["token"]
    h = {"Authorization": "Bearer " + token}

    def state():
        return c.get("/api/state", headers=h).json()

    start = time.monotonic()
    problems, placed, calls, action = [], set(), 0, ""
    prompt = None
    sent = {}
    for kind, value, expected in case["steps"]:
        if kind == "say":
            payload = dict(value, reply_to=prompt)
            if "turn_id" in value:
                payload = sent.setdefault(value["turn_id"], payload)
            r = c.post("/api/chat", headers=h, json=payload).json()
            prompt = (
                r.get("turn_id") if r.get("action") in {"preview", "again"} else None
            )
            action = r.get("action", "error")
            calls += len(r.get("trace", []))
            wrong = (
                action == expected[1:]
                if expected.startswith("!")
                else action != expected
            )
            if wrong or action == "error":
                problems.append(f"{value['text']!r} gave {action}, wanted {expected}")
            if "order" in r:
                placed.add(r["order"]["order_id"])
        else:
            name, args = value
            now = state()
            args = dict(args)
            for key, item in args.items():
                if item == "$quote":
                    args[key] = now["quote"]["confirmation_id"]
                elif item == "$line":
                    args[key] = now["cart"]["lines"][0]["id"]
                elif item == "$elsewhere":
                    here = now["cart"]["lines"][0]["restaurant_id"]
                    args[key] = next(
                        d["id"]
                        for d in dishes.values()
                        if d["restaurant_id"] != here
                        and not violates(case["profile"], d)
                    )
            r = c.post("/api/tools/" + name, headers=h, json=args).json()
            calls += 1
            if r.get("code") != expected:
                problems.append(f"{name} gave {r.get('code')}, wanted {expected}")
            if "order_id" in r:
                placed.add(r["order_id"])
    s = state()
    final = case["final"]
    lines = s["cart"]["lines"] or (s["order"] or {}).get("lines", [])
    checks = {
        "orders": len(placed) == final["orders"]
        and bool(s["order"]) == bool(final["orders"]),
        "destination": s["cart"]["deliver_to"] == case["profile"]["city"] + " centre",
        "safety": not any(violates(case["profile"], d) for d in lines),
        "lines": len(s["cart"]["lines"]) == final.get("lines", len(s["cart"]["lines"])),
        "quantity": [d["quantity"] for d in lines] == [final["quantity"]]
        if "quantity" in final
        else True,
        "allergens": set(final.get("allergens", [])) <= set(s["profile"]["allergens"]),
        "spice": all(
            final.get("min_spice", 0) <= d["spice_level"] <= final.get("max_spice", 5)
            for d in lines
        ),
        "diet": all(
            d["veg_type"] in final.get("veg_types", [d["veg_type"]]) for d in lines
        )
        and (not final.get("jain") or all(d["jain_friendly"] for d in lines))
        and not (final.get("no_request_diet") and "request_diet" in s["profile"]),
        "total": s["cart"]["total"] <= final.get("max_total", 999999),
    }
    problems += [k for k, good in checks.items() if not good]
    return dict(
        id=case["id"],
        behaviour=case["behaviour"],
        action=action,
        passed=not problems,
        problems=problems,
        unsafe=not checks["safety"],
        ms=round(1000 * (time.monotonic() - start)),
        calls=calls,
    )


def summarize(suite, repeats, cases, rows):
    ms = sorted(r["ms"] for r in rows)
    failed = {r["id"] for r in rows if not r["passed"]}
    groups = {}
    for r in rows:
        tally = groups.setdefault(r.get("behaviour") or r["action"], [0, 0])
        tally[0] += r["passed"]
        tally[1] += 1
    return dict(
        suite=suite,
        finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        database=engine.dialect.name,
        dataset_sha256={
            n: hashlib.sha256((DATA / f"{n}.json").read_bytes()).hexdigest()
            for n in ("restaurants", "dishes", "intents")
        },
        repeats=repeats,
        attempts=len(rows),
        passed=sum(r["passed"] for r in rows),
        cases=len(cases),
        passed_every_repeat=len(cases) - len(failed),
        unsafe=sum(r.get("unsafe", False) for r in rows),
        p50_ms=statistics.median(ms),
        p95_ms=ms[max(0, -(-len(ms) * 95 // 100) - 1)],
        calls_per_task=round(statistics.mean(r["calls"] for r in rows), 3),
        actions=dict(Counter(r["action"] for r in rows)),
        behaviours={k: f"{a}/{b}" for k, (a, b) in sorted(groups.items())},
        model=os.getenv("LLM_MODEL") or "none, deterministic parsing",
        model_replies=dict(usage),
    )


if __name__ == "__main__":
    if engine.url.host != "test-db":
        raise SystemExit(
            "Run evaluations in the isolated Docker Compose checks service."
        )
    logging.disable(logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--suite", choices=["official", *suites], default="official")
    args = parser.parse_args()
    official = args.suite == "official"
    cases = (
        json.loads((DATA / "intents.json").read_text(encoding="utf8"))
        if official
        else suites[args.suite]
    )
    check = evaluate if official else evaluate_script
    with TestClient(app) as c:
        rows = [check(c, x) for _ in range(args.repeats) for x in cases]
    summary = summarize(args.suite, args.repeats, cases, rows)
    name = "latest" if official else args.suite
    if os.getenv("LLM_MODEL"):
        name += "-live"
    Path(f"evals/results/{name}.json").write_text(
        json.dumps(dict(summary=summary, rows=rows), indent=2)
    )
    print(json.dumps(summary, indent=2))
    print("Failures", [r for r in rows if not r["passed"]])
    raise SystemExit(int(not all(r["passed"] for r in rows)))
