"""Decisions about assistant authority are made under the account row lock."""

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import HTTPException
from mcp import UrlElicitationRequiredError
from mcp.types import ElicitRequestURLParams
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from .db import authenticate, digest, engine, sessions, transact


class TokenOptions(BaseModel):
    name: str = Field(default="Assistant", min_length=1, max_length=40, pattern=r"\S")
    scope: Literal["read", "cart", "order"] = "order"


def denied(guard, action):
    if guard.get("kind") in {"eval", "browser"}:
        return None
    scope = guard.get("scope", "order")
    if scope == "order" or (
        scope == "cart"
        and action
        in {
            "add_to_cart",
            "update_cart_item",
            "replace_cart_item",
            "fill_cart",
            "clear_cart",
            "preview_order",
        }
    ):
        return None
    return {
        "code": "SCOPE_REQUIRED",
        "message": f"This token has {scope} access.",
        "next_step": "Ask the owner to perform this action in Twiggy.",
    }


def session_guard(token):
    with engine.begin() as conn:
        owner = authenticate(conn, token)
        guard = conn.scalar(
            select(sessions.c.guard)
            .where(sessions.c.key == digest(token))
            .with_for_update()
        )
        if guard is None:
            raise HTTPException(401, "Session ended")
        if guard.get("kind", "assistant") == "assistant":
            guard["last_used"] = time.time()
            conn.execute(
                update(sessions)
                .where(sessions.c.key == digest(token))
                .values(guard=guard)
            )
        return owner, guard


def advertise(token, packet):
    """Stateless MCP forgets initialize. Remember support until this token expires."""
    if not isinstance(packet, dict) or not isinstance(
        params := packet.get("params"), dict
    ):
        return
    meta = params.get("_meta")
    capabilities = (
        params.get("capabilities")
        if packet.get("method") == "initialize"
        else (
            meta.get("io.modelcontextprotocol/clientCapabilities")
            if isinstance(meta, dict)
            else None
        )
    )
    if not isinstance(capabilities, dict) or not isinstance(
        elicit := capabilities.get("elicitation"), dict
    ):
        return

    def remember(s):
        if "url" in elicit:
            s["guard"]["elicitation"] = "url"
        else:
            s["guard"].setdefault("elicitation", "form")

    transact(token, remember)


def account_url():
    host = os.getenv("PUBLIC_HOST")
    return ("https://" + host if host else "http://127.0.0.1:8080") + "/order/#/account"


def require_person(s):
    quote = s["quote"]
    decision = s["approval"]
    mode = s["guard"].get("elicitation")
    # Eval sandboxes have no person to ask, so their agent acknowledgement stands.
    # A token a person issued for an assistant always waits for that person.
    if not mode and not decision and s["guard"].get("kind") in ("browser", "eval"):
        return None
    if decision:
        if decision["key"] != s["session_key"]:
            return {
                "code": "CONFIRM_AGAIN",
                "next_step": "Resume checkout with the original assistant.",
            }
        if decision["accepted"]:
            return None
    else:
        s["approval"] = {"key": s["session_key"], "accepted": False}
    names = ", ".join(k["restaurant"] for k in quote["kitchens"])
    return {
        "code": "CONFIRM_AGAIN",
        "message": f"Approve the simulated ₹{quote['total']:,} order from {names} in Twiggy?",
        "next_step": "Open Account in Twiggy, review and approve, then retry the same confirmation ID.",
        "_url_mode": mode == "url",
    }


def wire_approval(result, confirmation_id):
    if result.pop("_url_mode", False):
        raise UrlElicitationRequiredError(
            [
                ElicitRequestURLParams(
                    message=result["message"],
                    url=account_url(),
                    elicitation_id=confirmation_id,
                )
            ]
        )


def decide(s, confirmation_id, accepted):
    if s["guard"].get("kind") != "browser" or not s["member"]:
        raise HTTPException(403, "Use a signed-in browser")
    quote = s["quote"]
    if (
        not quote
        or quote["confirmation_id"] != confirmation_id
        or quote["expires_at"] <= time.time()
        or quote["version"] != s["version"]
        or not s["approval"]
        or s["approval"]["accepted"]
    ):
        raise HTTPException(409, "This request is no longer pending")
    if accepted:
        s["approval"]["accepted"] = True
    else:
        s["quote"] = None
    return {"accepted": accepted}


class SpendingLimits(BaseModel):
    hourly: int = Field(default=6, ge=1, le=100, strict=True)
    daily: int = Field(default=10000, ge=1, le=1000000, strict=True)
    maximum: int = Field(default=5000, ge=1, le=1000000, strict=True)


IST = timezone(timedelta(hours=5, minutes=30))


def limited(message, step):
    return {"code": "LIMIT_REACHED", "message": message, "next_step": step}


def paused(guard):
    if guard.get("paused_until", 0) > time.time():
        return limited(
            "Assistant writes paused after repeated policy refusals.",
            "Review your restrictions in Account and wait three minutes before trying again.",
        )


def record_refusal(guard):
    if guard.get("kind") == "browser":
        return
    now = time.time()
    recent = [t for t in guard.get("refusals", []) if t > now - 60]
    recent.append(now)
    if len(recent) >= (100 if guard.get("kind") == "eval" else 5):
        guard.update(paused_until=now + 180, refusals=[])
    else:
        guard["refusals"] = recent


def charge(s, basket, now):
    """Reserve capacity only once all other checks pass, within placement's transaction."""
    guard = s.get("guard", {})
    if guard.get("kind") == "browser":
        return
    limits = SpendingLimits(**s["profile"].get("assistant_limits", {}))
    if guard.get("kind") == "eval":
        limits = SpendingLimits(hourly=100, daily=1000000, maximum=1000000)
    total = basket["total"]
    count = len(basket["kitchens"])
    recent = [t for t in guard.get("orders", []) if t > now - 3600]
    day = datetime.fromtimestamp(now, IST).date().isoformat()
    spent = guard.get("spent", 0) if guard.get("day") == day else 0
    if total > limits.maximum:
        return limited(
            f"Combined total exceeds the ₹{limits.maximum} assistant limit.",
            "Reduce the bag and preview again.",
        )
    if len(recent) + count > limits.hourly:
        return limited(
            f"Only {limits.hourly} orders per rolling hour are allowed.",
            "Wait for capacity or reduce the number of kitchens.",
        )
    if spent + total > limits.daily:
        return limited(
            f"Daily assistant limit of ₹{limits.daily} would be exceeded.",
            "Reduce the bag or wait until midnight in India.",
        )
    guard.update(orders=recent + [now] * count, day=day, spent=spent + total)


def pause_end(token):
    with engine.connect() as conn:
        owner = authenticate(conn, token)
        values = conn.scalars(
            select(sessions.c.guard).where(
                sessions.c.owner == owner, sessions.c.expires > time.time()
            )
        )
        return max((g["paused_until"] for g in values if paused(g)), default=None)
