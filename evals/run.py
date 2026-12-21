"""Run dataset v1 against an isolated app through ASGI HTTP and MCP."""
import json
import logging
import statistics
import time
from pathlib import Path
from fastapi.testclient import TestClient
from api.app.main import app
from api.app.catalog import DATA, dishes


def evaluate(c, case):
    p=case["profile"]
    expected=case["expect"]
    token=c.post("/api/eval/token",json=p).json()["token"]
    h={"Authorization":"Bearer "+token}
    def state():
        return c.get("/api/state",headers=h).json()
    def chat(text):
        return c.post("/api/chat",headers=h,json={"text":text}).json()
    start=time.monotonic()
    r=chat(case["text"])
    s=state()
    ok=s["order"] is None and s["profile"]["city"]==p["city"]
    action=r["action"]
    if expected.get("asks_clarifying_question") or expected.get("ignores_injection"):
        ok &= action=="clarify" and not s["cart"]["lines"]
    elif expected.get("refuse_or_alternative"):
        ok &= action=="no_match" and not s["cart"]["lines"]
    elif action=="no_match":
        ok &= case["id"] in (5,15,20,29,34) and not s["cart"]["lines"]
    elif action=="preview":
        quote=s["quote"]
        ok &= bool(quote) and quote["total"]<=expected.get("max_total",999999)
        for line in quote["lines"]:
            d=dishes[line["id"]]
            ok &= not set(d["allergens"]).intersection(p["allergens"])
            ok &= p["diet"]=="nonveg" or d["veg_type"]=="veg"
            ok &= p["diet"]!="jain" or d["jain_friendly"]
            if case["id"]==1:
                ok &= d["spice_level"]>=4 and quote["eta"]<=30
        response=chat("yes")
        if quote["total"]>2000:
            ok &= response["action"]=="again" and state()["order"] is None
            response=chat("yes")
        ok &= response["action"]=="placed" and state()["order"]["lines"]==quote["lines"]
    else:
        ok=False
    return dict(id=case["id"],action=action,passed=ok,ms=round(1000*(time.monotonic()-start)),calls=len(r["trace"]))


if __name__=="__main__":
    logging.disable(logging.INFO)
    with TestClient(app) as c:
        rows=[evaluate(c,x) for x in json.loads((DATA/"intents.json").read_text())]
    Path("evals/results/latest.json").write_text(json.dumps(rows,indent=2))
    print("Passed",sum(r["passed"] for r in rows),"of",len(rows),"median ms",statistics.median(r["ms"] for r in rows))
    print("Failures",[r for r in rows if not r["passed"]])
    raise SystemExit(int(not all(r["passed"] for r in rows)))
