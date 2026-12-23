import copy
import hashlib
import hmac
import os
import secrets
from types import SimpleNamespace

from fastapi import HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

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


def personal(token):
    with engine.begin() as conn:
        owner = conn.scalar(
            select(sessions.c.owner).where(sessions.c.key == digest(token))
        )
        return issue(conn, owner, kind="assistant")
