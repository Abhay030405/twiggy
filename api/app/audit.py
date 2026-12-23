"""An account lock serializes security decisions with the actions they describe."""

import json
import time

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select, update

from .db import accounts, authenticate, digest, engine, security_log, sessions
from .policy import ALIASES


def fingerprint(value):
    def encode(obj):
        if isinstance(obj, BaseModel):
            return obj.model_dump(mode="json")
        raise TypeError(type(obj).__name__)

    return digest(
        json.dumps(value, default=encode, sort_keys=True, separators=(",", ":"))
    )


def decision(result, tool):
    data = result if isinstance(result, dict) else {}
    code = data.get("code") or data.get("setup")
    if code:
        for reason in data.get("reasons", []):
            if reason in ALIASES:
                return "blocked", "allergen:" + reason
            if reason in ("DIET", "CLOSED", "OUTSIDE_CITY", "PREFERENCE"):
                return "blocked", reason.lower()
        rule = {
            "OVER_LIMIT": "budget",
            "CART_CHANGED": "stale_quote",
            "LIMIT_REACHED": "limit",
        }.get(code, code.lower())
        return "blocked", rule
    if tool == "place_order":
        return "allowed", "approved_by:" + data.get("approved_by", "legacy")
    if data.get("accepted") is False:
        return "blocked", "declined"
    if tool == "decision" and result is None:
        return "blocked", "no_consent"
    return "allowed", "ok"


def record(conn, owner, token, tool, args, result):
    head = conn.scalar(
        select(accounts.c.audit_head).where(accounts.c.key == owner).with_for_update()
    ) or {"seq": 0, "checksum": ""}
    seq = head["seq"] + 1
    outcome, rule = decision(result, tool)
    entry = {
        "at": time.time(),
        "actor": digest("audit:" + digest(token))[:16],
        "tool": tool,
        "arguments": fingerprint(args),
        "decision": outcome,
        "rule": rule,
        "previous": head["checksum"],
    }
    checksum = fingerprint([owner, seq, entry])
    conn.execute(
        security_log.insert().values(
            owner=owner, seq=seq, entry=entry, checksum=checksum
        )
    )
    conn.execute(
        update(accounts)
        .where(accounts.c.key == owner)
        .values(audit_head={"seq": seq, "checksum": checksum})
    )


def refused(token, tool, args, result):
    if isinstance(result, dict) and "code" in result:
        with engine.begin() as conn:
            record(conn, authenticate(conn, token), token, tool, args, result)
    return result


def inspect(token, verify=False):
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
        owner = authenticate(conn, token)
        guard = conn.scalar(
            select(sessions.c.guard).where(sessions.c.key == digest(token))
        )
        if guard.get("kind") != "browser":
            raise HTTPException(403, "Use Account")
        query = select(security_log).where(security_log.c.owner == owner)
        if not verify:
            return {
                "entries": [
                    {
                        k: row.entry.get(k)
                        for k in ("at", "tool", "actor", "decision", "rule")
                    }
                    for row in conn.execute(
                        query.order_by(security_log.c.seq.desc()).limit(25)
                    )
                ]
            }
        previous = ""
        count = 0
        for row in conn.execute(query.order_by(security_log.c.seq)).yield_per(256):
            count += 1
            if (
                row.seq != count
                or not isinstance(row.entry, dict)
                or row.entry.get("previous") != previous
                or fingerprint([owner, count, row.entry]) != row.checksum
            ):
                return {"valid": False, "position": count}
            previous = row.checksum
        head = conn.scalar(select(accounts.c.audit_head).where(accounts.c.key == owner))
        return {
            "valid": head == ({"seq": count, "checksum": previous} if count else None),
            "count": count,
        }
