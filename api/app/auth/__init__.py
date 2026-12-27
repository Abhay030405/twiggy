import copy
import hashlib
import hmac
import os
import secrets
import time
from types import SimpleNamespace

from fastapi import HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..audit import record
from ..cart import release, run
from ..db import (
    accounts,
    authenticate,
    create,
    digest,
    engine,
    issue,
    load,
    members,
    oauth_grants,
    save,
    sessions,
)


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    password: str = Field(min_length=10, max_length=128)


def encode(password, salt):
    value = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=3, maxmem=67108864
    )
    return salt + "." + value.hex()


def cookie(response: Response, token):
    response.set_cookie(
        "twiggy",
        token,
        httponly=True,
        samesite="strict",
        secure=bool(os.getenv("PUBLIC_HOST")),
        max_age=604800,
    )
    return {"signed_in": True}


def guest_of(conn, token):
    """The guest account behind a browser cookie, or None."""
    try:
        owner = authenticate(conn, token or "")
    except HTTPException:
        return None
    member = conn.scalar(select(members.c.email).where(members.c.owner == owner))
    return None if member else owner


def register(credentials, profile, token=None):
    """Create an account. A guest keeps their bag, preferences and group."""
    member = dict(
        email=credentials.email.lower(),
        password=encode(credentials.password, secrets.token_hex(16)),
    )
    try:
        with engine.begin() as conn:
            if owner := guest_of(conn, token):
                conn.execute(members.insert().values(owner=owner, **member))
                conn.execute(
                    accounts.update()
                    .where(accounts.c.key == owner)
                    .values(sandbox=False)
                )
                # Anyone who copied the guest session must not inherit the account.
                conn.execute(sessions.delete().where(sessions.c.owner == owner))
                return issue(conn, owner)
        return create(profile, member)
    except IntegrityError:
        raise HTTPException(409, "This email is unavailable")


def carry_bag(conn, guest, owner):
    """Move a guest's bag into their account, under the account's own rules."""
    old = {k: load(conn, k, True) for k in sorted((guest, owner))}
    bag, account = old[guest]["cart"], old[owner]
    if not bag:
        return 0
    draft = dict(copy.deepcopy(account), cart={})
    release(draft["profile"])
    for dish_id, quantity in bag.items():
        item = dict(dish_id=dish_id, quantity=quantity, separate_kitchen=True)
        run(draft, "add_to_cart", SimpleNamespace(**item))
    if draft["cart"]:
        draft.update(version=account["version"] + 1, quote=None)
        save(conn, owner, account, draft)
    return len(bag) - len(draft["cart"])


def login(credentials, token=None):
    with engine.connect() as conn:
        member = conn.execute(
            select(members).where(members.c.email == credentials.email.lower())
        ).first()
    salt = member.password.split(".")[0] if member else secrets.token_hex(16)
    encoded = encode(credentials.password, salt)
    if not member or not hmac.compare_digest(encoded, member.password):
        raise HTTPException(401, "Invalid credentials")
    with engine.begin() as conn:
        left_out = 0
        if guest := guest_of(conn, token):
            left_out = carry_bag(conn, guest, member.owner)
            conn.execute(sessions.delete().where(sessions.c.owner == guest))
        return issue(conn, member.owner), left_out


def revoke(token):
    with engine.begin() as conn:
        conn.execute(sessions.delete().where(sessions.c.key == digest(token)))


def browser_owner(conn, token):
    owner = authenticate(conn, token)
    guard = conn.scalar(select(sessions.c.guard).where(sessions.c.key == digest(token)))
    if not guard or guard.get("kind") != "browser":
        raise HTTPException(403, "Use Account")
    return owner


def personal(token, options):
    with engine.begin() as conn:
        owner = browser_owner(conn, token)
        credential = issue(conn, owner, kind="assistant", **options.model_dump())
        record(conn, owner, token, "create_token", options, {})
        return credential


def connected(token, revoke_id=None):
    with engine.begin() as conn:
        owner = browser_owner(conn, token)
        state = load(conn, owner, revoke_id is not None)
        items = []
        rows = conn.execute(
            select(sessions).where(
                sessions.c.owner == owner, sessions.c.expires > time.time()
            )
        )
        for row in rows:
            g = row.guard
            if g.get("kind", "assistant") != "assistant":
                continue
            ref = digest("audit:" + row.key)[:16]
            if ref == revoke_id:
                conn.execute(sessions.delete().where(sessions.c.key == row.key))
                # A connector's refresh token must not bring the access back.
                conn.execute(
                    oauth_grants.delete().where(oauth_grants.c.access_key == row.key)
                )
                if state["approval"] and state["approval"]["key"] == row.key:
                    save(conn, owner, state, dict(state, quote=None, approval=None))
                record(conn, owner, token, "revoke_token", ref, {})
                return {"revoked": True}
            items.append(
                {
                    "id": ref,
                    "name": g.get("name", "Assistant"),
                    "scope": g.get("scope", "order"),
                    "last_used": g.get("last_used"),
                    "expires": row.expires,
                }
            )
        if revoke_id is not None:
            raise HTTPException(404, "Assistant not found")
        return {"assistants": items}
