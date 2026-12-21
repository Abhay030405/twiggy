import hashlib
import os
import secrets
import time
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    ForeignKey,
    MetaData,
    String,
    Table,
    create_engine,
    select,
    update,
)
from sqlalchemy.engine import URL, make_url


def database_url():
    if path := os.getenv("DATABASE_URL_FILE"):
        url = make_url(Path(path).read_text().strip())
    elif configured := os.getenv("DATABASE_URL"):
        url = make_url(configured)
    elif password := os.getenv("PGPASSWORD"):
        url = URL.create(
            "postgresql+psycopg",
            username="twiggy",
            password=password,
            host=os.getenv("PGHOST", "db"),
            port=5432,
            database="twiggy",
        )
    else:
        raise RuntimeError(
            "PostgreSQL configuration missing. Start with docker compose up --build."
        )
    if url.drivername != "postgresql+psycopg" or url.host not in {"db", "test-db"}:
        raise RuntimeError("Twiggy requires the PostgreSQL service in Docker Compose.")
    return url


url = database_url()
engine = create_engine(url, pool_pre_ping=True)
metadata = MetaData()
accounts = Table(
    "accounts",
    metadata,
    Column("key", String(64), primary_key=True),
    Column("state", JSON, nullable=False),
)
members = Table(
    "members",
    metadata,
    Column("email", String(254), primary_key=True),
    Column("password", String(256), nullable=False),
    Column("owner", ForeignKey(accounts.c.key), unique=True, nullable=False),
)
sessions = Table(
    "sessions",
    metadata,
    Column("key", String(64), primary_key=True),
    Column("owner", ForeignKey(accounts.c.key), nullable=False),
    Column("expires", BigInteger, nullable=False),
)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(conn, owner):
    token = "twg_" + secrets.token_urlsafe(32)
    conn.execute(
        sessions.insert().values(
            key=digest(token), owner=owner, expires=int(time.time()) + 86400 * 7
        )
    )
    return token


def create(profile, member=None):
    owner = secrets.token_hex(32)
    with engine.begin() as conn:
        conn.execute(
            accounts.insert().values(
                key=owner,
                state={
                    "profile": profile,
                    "cart": {},
                    "version": 0,
                    "orders": {},
                    "quote": None,
                },
            )
        )
        if member:
            conn.execute(members.insert().values(owner=owner, **member))
        return issue(conn, owner)


def transact(token, fn, write=True):
    with engine.begin() as conn:
        key = conn.scalar(
            select(sessions.c.owner).where(
                sessions.c.key == digest(token), sessions.c.expires > time.time()
            )
        )
        query = select(accounts.c.state).where(accounts.c.key == key)
        state = conn.scalar(query.with_for_update() if write else query)
        if state is None:
            raise HTTPException(401, "Invalid token")
        result = fn(state)
        if write:
            conn.execute(
                update(accounts).where(accounts.c.key == key).values(state=state)
            )
        return result
