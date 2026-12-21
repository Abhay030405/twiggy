import hashlib
import hmac
import os
import secrets

from fastapi import HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..db import create, digest, engine, issue, members, sessions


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


def register(credentials, profile):
    try:
        return create(
            profile,
            dict(
                email=credentials.email.lower(),
                password=encode(credentials.password, secrets.token_hex(16)),
            ),
        )
    except IntegrityError:
        raise HTTPException(409, "This email is unavailable")


def login(credentials):
    with engine.connect() as conn:
        member = conn.execute(
            select(members).where(members.c.email == credentials.email.lower())
        ).first()
    salt = member.password.split(".")[0] if member else secrets.token_hex(16)
    encoded = encode(credentials.password, salt)
    if not member or not hmac.compare_digest(encoded, member.password):
        raise HTTPException(401, "Invalid credentials")
    with engine.begin() as conn:
        return issue(conn, member.owner)


def revoke(token):
    with engine.begin() as conn:
        conn.execute(sessions.delete().where(sessions.c.key == digest(token)))


def personal(token):
    with engine.begin() as conn:
        owner = conn.scalar(
            select(sessions.c.owner).where(sessions.c.key == digest(token))
        )
        return issue(conn, owner)
