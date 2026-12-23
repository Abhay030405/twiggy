import json

import pytest
from sqlalchemy import select

from api.app.db import engine, owner_of, security_log
from api.tests.integration.test_account import mcp, ready


@pytest.mark.parametrize("tamper", ["edit", "gap", "tail"])
def test_security_log(browser, client, tamper):
    b = ready(browser())
    token = b("token")["token"]
    mcp(client, token, "add_to_cart", dish_id="D0001")
    mcp(client, token, "place_order", confirmation_id="invalid")
    assert (
        client.get(
            "/api/assistant/activity", headers={"Authorization": "Bearer " + token}
        ).status_code
        == 403
    )
    check = "assistant/activity?verify=true"
    report = b(check, "GET")
    assert report["valid"] and report["count"] >= 4
    rows = b("assistant/activity", "GET")["entries"]
    assert rows[0]["rule"] == "stale_quote"
    assert b.cookie not in json.dumps(rows)
    stranger = browser()
    assert stranger("assistant/activity", "GET")["entries"] == []
    with engine.begin() as conn:
        owner = security_log.c.owner == owner_of(token)
        entries = list(conn.scalars(select(security_log.c.entry).where(owner)))
        encoded = json.dumps(entries)
        assert all(
            value not in encoded
            for value in (token, b.cookie, "Flat 4", "invalid", "D0001")
        )
        target = owner & (
            security_log.c.seq == (report["count"] if tamper == "tail" else 2)
        )
        if tamper == "edit":
            conn.execute(
                security_log.update().where(target).values(entry={"rule": "ok"})
            )
        else:
            conn.execute(security_log.delete().where(target))
    assert not b(check, "GET")["valid"]
    assert stranger(check, "GET")["valid"]
