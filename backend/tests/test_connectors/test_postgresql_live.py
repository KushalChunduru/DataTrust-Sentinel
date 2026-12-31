"""The PostgreSQL connector and incremental profiling against a real server."""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.connectors.base import ConnectionConfig
from app.connectors.postgresql import PostgreSQLConnector
from app.models.asset import Asset
from app.models.source import Source
from app.services import data_access
from tests.conftest import ORG_ID


def _connection() -> dict:
    url = make_url(data_access.settings.DATABASE_URL)
    settings = {"host": url.host, "port": url.port or 5432, "database": url.database, "username": url.username}
    if url.password:
        os.environ["DTS_SOURCE_TEST_PASSWORD"] = url.password
        settings["password_env"] = "DTS_SOURCE_TEST_PASSWORD"
    return settings


@pytest.fixture
async def orders(db):
    await db.execute(text("DROP TABLE IF EXISTS live_orders"))
    await db.execute(
        text("CREATE TABLE live_orders (id bigint primary key, amount numeric, updated_at timestamptz default now())")
    )
    await db.execute(text("INSERT INTO live_orders (id, amount) SELECT g, g % 7 FROM generate_series(1, 100) g"))
    await db.commit()
    yield
    await db.rollback()
    await db.execute(text("DROP TABLE live_orders"))
    await db.commit()


async def test_connector_reads_schema_and_rows(orders):
    connector = PostgreSQLConnector(ConnectionConfig(name="t", type="postgresql"), _connection())
    try:
        assert await connector.test_connection()
        assert "live_orders" in await connector.get_tables()
        assert await connector.get_row_count("live_orders") == 100
        columns = (await connector.get_schema())["tables"]["live_orders"]
        assert [c["column_name"] for c in columns] == ["id", "amount", "updated_at"]
        assert len(await connector.get_sample("live_orders", 5)) <= 100
        assert len(await connector.execute_query("SELECT id FROM live_orders WHERE id <= 3")) == 3
        assert await connector.get_profiling_metrics("live_orders")
    finally:
        await connector.close()


async def test_incremental_profile_reads_only_changed_rows(db, orders):
    source = Source(org_id=ORG_ID, name="pg", source_type="postgresql", connection_params=_connection())
    db.add(source)
    await db.flush()
    asset = Asset(source_id=source.id, name="live_orders", fully_qualified_name="live_orders", asset_type="table")
    db.add(asset)
    await db.commit()

    full = await data_access.profile_asset(db, asset)
    assert full["row_count"] == 100 and full["mode"] == "full"

    unchanged = await data_access.profile_asset(db, asset, full, incremental=True)
    assert unchanged["mode"] == "incremental" and unchanged["sample_size"] == 0
    assert unchanged["columns"] == full["columns"]

    await db.execute(text("INSERT INTO live_orders (id, amount) VALUES (101, NULL), (102, 500)"))
    await db.commit()
    changed = await data_access.profile_asset(db, asset, unchanged, incremental=True)
    assert (changed["row_count"], changed["sample_size"], changed["sampling_method"]) == (102, 2, "watermark")
    amount = next(c for c in changed["columns"] if c["column_name"] == "amount")
    assert amount["null_count"] == 1
