import hashlib
import os
import secrets
from pathlib import Path
from sqlalchemy import create_engine, MetaData, Table, Column, String, JSON, select, update
from fastapi import HTTPException

url = os.getenv("DATABASE_URL", "sqlite:///data/local.db")
if path := os.getenv("DATABASE_URL_FILE"):
    url = Path(path).read_text().strip()
engine = create_engine(url, pool_pre_ping=True)
metadata = MetaData()
accounts = Table("accounts", metadata, Column("key", String(64), primary_key=True),
                 Column("state", JSON, nullable=False))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create(profile):
    token = "twg_" + secrets.token_urlsafe(32)
    with engine.begin() as conn:
        conn.execute(accounts.insert().values(key=digest(token), state={
            "profile": profile, "cart": {}, "version": 0, "orders": {}, "quote": None
        }))
    return token


def transact(token, fn, write=True):
    key = digest(token)
    with engine.begin() as conn:
        if write and engine.dialect.name == "sqlite":
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        query = select(accounts.c.state).where(accounts.c.key == key)
        state = conn.scalar(query.with_for_update() if write else query)
        if state is None:
            raise HTTPException(401, "Invalid token")
        result = fn(state)
        if write:
            conn.execute(update(accounts).where(accounts.c.key == key).values(state=state))
        return result
