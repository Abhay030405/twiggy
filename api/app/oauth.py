"""OAuth 2.1 sign-in for remote MCP clients, such as claude.ai custom connectors.

Clients register themselves (RFC 7591), send the person to Twiggy to sign in and
allow access, then trade a single-use code and its PKCE verifier for an ordinary
assistant token. That token carries the same scope, limits, owner approval above
₹2,000 and revocation as one created in Account.
"""

import base64
import hashlib
import hmac
import os
import secrets
import time
from typing import Annotated
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update

from .audit import record
from .db import digest, engine, issue, members, oauth_clients, oauth_grants, sessions
from .traffic import throttle

router = APIRouter()
SCOPES = ["read", "cart", "order"]
PENDING = 600  # seconds to sign in and allow
CODE = 120  # seconds to trade a code
REFRESH = 86400 * 30


def base(request: Request) -> str:
    host = os.getenv("PUBLIC_HOST", "")
    if "." in host and not host.startswith(":"):
        return "https://" + host
    return str(request.base_url).rstrip("/")


def resource(request: Request) -> str:
    return base(request) + "/mcp"


def challenge_header(request: Request) -> str:
    """Sent with a 401 from /mcp so a client can find the sign-in."""
    meta = base(request) + "/.well-known/oauth-protected-resource"
    return f'Bearer resource_metadata="{meta}", scope="order"'


def oauth_error(code, description, status=400):
    return JSONResponse(
        {"error": code, "error_description": description},
        status,
        headers={"Cache-Control": "no-store"},
    )


def limit(request: Request, bucket: str):
    host = request.client.host if request.client else "unknown"
    return throttle(host, bucket, 30)


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
def protected_resource(request: Request):
    return {
        "resource": resource(request),
        "authorization_servers": [base(request)],
        "scopes_supported": SCOPES,
        "bearer_methods_supported": ["header"],
        "resource_name": "Twiggy Genie",
    }


@router.get("/.well-known/oauth-authorization-server")
def authorization_server(request: Request):
    root = base(request)
    return {
        "issuer": root,
        "authorization_endpoint": root + "/oauth/authorize",
        "token_endpoint": root + "/oauth/token",
        "registration_endpoint": root + "/oauth/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": SCOPES,
    }


def allowed_redirect(uri: str) -> bool:
    if len(uri) > 500 or "#" in uri:
        return False
    parts = urlsplit(uri)
    if parts.scheme == "https" and parts.hostname:
        return True
    # Desktop clients listen on a loopback port (RFC 8252).
    return parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1"}


def matches(registered: list[str], uri: str) -> bool:
    if uri in registered:
        return True
    given = urlsplit(uri)
    if given.scheme != "http" or given.hostname not in {"localhost", "127.0.0.1"}:
        return False
    # A loopback client picks its port each time, so only the port may differ.
    for r in registered:
        known = urlsplit(r)
        if (known.scheme, known.hostname, known.path, known.query) == (
            given.scheme,
            given.hostname,
            given.path,
            given.query,
        ):
            return True
    return False


class Registration(BaseModel):
    redirect_uris: list[str] = Field(min_length=1, max_length=5)
    client_name: str = Field(default="Assistant", max_length=200)


@router.post("/oauth/register", status_code=201)
def register(body: Registration, request: Request):
    if stop := limit(request, "oauth-register"):
        return stop
    if not all(allowed_redirect(u) for u in body.redirect_uris):
        return oauth_error("invalid_redirect_uri", "Use https, or http on loopback")
    name = " ".join(body.client_name.split())[:40] or "Assistant"
    client_id = "twc_" + secrets.token_urlsafe(24)
    with engine.begin() as conn:
        conn.execute(
            insert(oauth_clients).values(
                id=client_id,
                name=name,
                redirect_uris=body.redirect_uris,
                created=time.time(),
            )
        )
    return JSONResponse(
        {
            "client_id": client_id,
            "client_id_issued_at": int(time.time()),
            "client_name": name,
            "redirect_uris": body.redirect_uris,
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
        201,
    )


def strongest(scope: str | None) -> str:
    asked = [s for s in (scope or "order").split() if s in SCOPES]
    return max(asked, key=SCOPES.index) if asked else "read"


@router.get("/oauth/authorize")
def authorize(
    request: Request,
    client_id: str = "",
    redirect_uri: str = "",
    response_type: str = "",
    code_challenge: str = "",
    code_challenge_method: str = "",
    state: str = "",
    scope: str | None = None,
):
    if stop := limit(request, "oauth-authorize"):
        return stop
    with engine.connect() as conn:
        client = conn.execute(
            select(oauth_clients).where(oauth_clients.c.id == client_id[:64])
        ).first()
    # Without a known client and its exact address, sending the person on is unsafe.
    if not client or not matches(client.redirect_uris, redirect_uri):
        raise HTTPException(400, "Unknown client or redirect address")

    def fail(code):
        query = {"error": code, **({"state": state} if state else {})}
        sep = "&" if "?" in redirect_uri else "?"
        return RedirectResponse(redirect_uri + sep + urlencode(query), 302)

    if response_type != "code":
        return fail("unsupported_response_type")
    if code_challenge_method != "S256" or not 43 <= len(code_challenge) <= 128:
        return fail("invalid_request")
    if len(state) > 500:
        return fail("invalid_request")
    request_id = secrets.token_urlsafe(24)
    with engine.begin() as conn:
        conn.execute(
            insert(oauth_grants).values(
                id=request_id,
                client_id=client.id,
                redirect_uri=redirect_uri,
                challenge=code_challenge,
                scope=strongest(scope),
                state=state or None,
                expires=time.time() + PENDING,
            )
        )
    return RedirectResponse("/connect/?" + urlencode({"request": request_id}), 302)


def pending(conn, request_id):
    row = conn.execute(
        select(oauth_grants, oauth_clients.c.name)
        .join(oauth_clients)
        .where(
            oauth_grants.c.id == request_id[:64],
            oauth_grants.c.owner.is_(None),
            oauth_grants.c.code_hash.is_(None),
            oauth_grants.c.refresh_hash.is_(None),
            oauth_grants.c.expires > time.time(),
        )
    ).first()
    if not row:
        raise HTTPException(404, "This sign-in link has expired. Start again in the app.")
    return row


def member_owner(conn, token):
    """The signed-in member behind a browser cookie. Guests and tokens are refused."""
    guard = conn.execute(
        select(sessions.c.owner, sessions.c.guard).where(
            sessions.c.key == digest(token or ""), sessions.c.expires > time.time()
        )
    ).first()
    if not guard or guard.guard.get("kind") != "browser":
        raise HTTPException(403, "Use a signed-in browser")
    if not conn.scalar(select(members.c.email).where(members.c.owner == guard.owner)):
        raise HTTPException(403, "SIGN_IN_REQUIRED")
    return guard.owner


@router.get("/api/oauth/requests/{request_id}")
def describe(request_id: str, request: Request):
    with engine.connect() as conn:
        member_owner(conn, request.cookies.get("twiggy"))
        row = pending(conn, request_id)
    return {
        "client": row.name,
        "redirect_host": urlsplit(row.redirect_uri).hostname,
        "scope": row.scope,
    }


class Decision(BaseModel):
    allow: bool


@router.post("/api/oauth/requests/{request_id}")
def decide(request_id: str, decision: Decision, request: Request):
    token = request.cookies.get("twiggy")
    with engine.begin() as conn:
        owner = member_owner(conn, token)
        row = pending(conn, request_id)
        sep = "&" if "?" in row.redirect_uri else "?"
        extra = {"state": row.state} if row.state else {}
        if not decision.allow:
            conn.execute(oauth_grants.delete().where(oauth_grants.c.id == row.id))
            query = urlencode({"error": "access_denied", **extra})
            return {"redirect": row.redirect_uri + sep + query}
        code = "twa_" + secrets.token_urlsafe(32)
        conn.execute(
            update(oauth_grants)
            .where(oauth_grants.c.id == row.id)
            .values(owner=owner, code_hash=digest(code), expires=time.time() + CODE)
        )
        record(
            conn,
            owner,
            token,
            "connect_assistant",
            {"name": row.name, "scope": row.scope},
            {},
        )
    return {"redirect": row.redirect_uri + sep + urlencode({"code": code, **extra})}


def verifier_ok(verifier: str, challenge: str) -> bool:
    if not 43 <= len(verifier) <= 128:
        return False
    hashed = hashlib.sha256(verifier.encode("ascii", "replace")).digest()
    expected = base64.urlsafe_b64encode(hashed).rstrip(b"=").decode()
    return hmac.compare_digest(expected, challenge)


def grant_tokens(conn, row, name):
    access = issue(conn, row.owner, kind="assistant", name=name, scope=row.scope)
    refresh = "twr_" + secrets.token_urlsafe(32)
    conn.execute(
        update(oauth_grants)
        .where(oauth_grants.c.id == row.id)
        .values(
            code_hash=None,
            refresh_hash=digest(refresh),
            access_key=digest(access),
            expires=time.time() + REFRESH,
        )
    )
    session = conn.scalar(select(sessions.c.expires).where(sessions.c.key == digest(access)))
    return JSONResponse(
        {
            "access_token": access,
            "token_type": "Bearer",
            "expires_in": int(session - time.time()),
            "refresh_token": refresh,
            "scope": row.scope,
        },
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


FormText = Annotated[str, Form()]


@router.post("/oauth/token")
def token(
    request: Request,
    grant_type: FormText = "",
    code: FormText = "",
    redirect_uri: FormText = "",
    client_id: FormText = "",
    code_verifier: FormText = "",
    refresh_token: FormText = "",
):
    if stop := limit(request, "oauth-token"):
        return stop
    now = time.time()
    with engine.begin() as conn:
        if grant_type == "authorization_code":
            # Taking the code and clearing it is one step, so a code works once.
            row = conn.execute(
                update(oauth_grants)
                .where(
                    oauth_grants.c.code_hash == digest(code),
                    oauth_grants.c.expires > now,
                )
                .values(code_hash=None, expires=now)
                .returning(*oauth_grants.c)
            ).first()
            if not row:
                return oauth_error("invalid_grant", "The code is invalid or used")
            if (
                row.client_id != client_id
                or row.redirect_uri != redirect_uri
                or not verifier_ok(code_verifier, row.challenge)
            ):
                return oauth_error("invalid_grant", "The code does not match")
        elif grant_type == "refresh_token":
            row = conn.execute(
                select(oauth_grants)
                .where(
                    oauth_grants.c.refresh_hash == digest(refresh_token),
                    oauth_grants.c.expires > now,
                )
                .with_for_update()
            ).first()
            if not row or (client_id and row.client_id != client_id):
                return oauth_error("invalid_grant", "The refresh token is invalid")
            # Rotation: the old access token and refresh token stop working now.
            if row.access_key:
                conn.execute(sessions.delete().where(sessions.c.key == row.access_key))
        else:
            return oauth_error("unsupported_grant_type", "Use authorization_code")
        name = conn.scalar(
            select(oauth_clients.c.name).where(oauth_clients.c.id == row.client_id)
        )
        return grant_tokens(conn, row, name or "Assistant")
