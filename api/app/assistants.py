"""Decisions about assistant authority are made under the account row lock."""

import os
import time

from fastapi import HTTPException
from mcp import UrlElicitationRequiredError
from mcp.types import ElicitRequestURLParams
from sqlalchemy import select

from .db import authenticate, digest, engine, sessions, transact


def session_kind(token):
    with engine.connect() as conn:
        authenticate(conn, token)
        guard = conn.scalar(
            select(sessions.c.guard).where(sessions.c.key == digest(token))
        )
        return (guard or {}).get("kind", "assistant")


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
    if not mode and not decision:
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
