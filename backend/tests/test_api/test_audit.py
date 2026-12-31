"""The audit trail is written automatically, chained, and cannot be changed."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


async def test_writes_are_logged_and_chained(client, admin, db):
    await asyncio.gather(
        *[client.post("/api/v1/sources", headers=admin, json={"name": f"s{i}", "source_type": "csv"}) for i in range(5)]
    )
    listed = (await client.get("/api/v1/audit", headers=admin, params={"limit": 50})).json()
    events = sorted(listed["items"], key=lambda e: e["timestamp"])
    assert len(events) == 5
    assert events[0]["response_status"] == 201
    for previous, current in zip(events, events[1:], strict=False):
        assert current["prev_hash"] == previous["row_hash"], "concurrent writers must not fork the chain"

    none = (await client.get("/api/v1/audit", headers=admin, params={"ip_address": "10.9.9.9"})).json()
    assert none["items"] == []


async def test_events_cannot_be_updated(client, admin, db):
    await client.post("/api/v1/sources", headers=admin, json={"name": "s", "source_type": "csv"})
    with pytest.raises(DBAPIError):
        await db.execute(text("UPDATE audit_event SET action = 'x'"))
    await db.rollback()
