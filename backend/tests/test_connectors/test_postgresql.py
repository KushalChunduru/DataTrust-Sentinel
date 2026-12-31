"""Against the real test database, through the connector and the live-source used by rules."""

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.connectors.base import ConnectionConfig, QueryBudget
from app.connectors.postgresql import PostgreSQLConnector
from tests.conftest import TEST_DB


def _connector(**extra) -> PostgreSQLConnector:
    url = make_url(TEST_DB)
    raw = {"host": url.host, "port": url.port, "database": url.database, "username": url.username} | extra
    return PostgreSQLConnector(ConnectionConfig(name="t", type="postgresql"), raw)


async def test_connect_discover_and_stay_read_only(db):
    await db.execute(text("DROP TABLE IF EXISTS connector_probe"))
    await db.execute(text("CREATE TABLE connector_probe (id int, email text)"))
    await db.execute(text("INSERT INTO connector_probe VALUES (1, 'a@x.io'), (2, NULL)"))
    await db.commit()
    connector = _connector()
    try:
        assert await connector.test_connection()
        schema = await connector.get_schema()
        assert [c["column_name"] for c in schema["tables"]["connector_probe"]] == ["id", "email"]
        assert "connector_probe" in await connector.get_tables()
        assert len(await connector.get_sample("connector_probe", 1)) == 1
        with pytest.raises(PermissionError):
            await connector.execute_query("DELETE FROM connector_probe", QueryBudget())
        assert len(await connector.execute_query("SELECT * FROM connector_probe")) == 2
    finally:
        await connector.close()
        await db.execute(text("DROP TABLE connector_probe"))
        await db.commit()


def test_password_variable_must_be_reserved_for_sources():
    connector = PostgreSQLConnector(ConnectionConfig(name="t", type="postgresql"), {"password_env": "DTS_SECRET_KEY"})
    with pytest.raises(ValueError):
        connector._dsn()
