import sqlite3

import pytest

from app.connectors.base import ConnectionConfig
from app.connectors.sqlite import SQLiteConnector

pytest.importorskip("aiosqlite")


async def test_sqlite_connector_reads_schema_rows_and_metrics(tmp_path):
    path = tmp_path / "shop.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE item (id integer primary key, price real)")
        db.executemany("INSERT INTO item (price) VALUES (?)", [(1.5,), (None,), (3.0,)])
    db.close()

    connector = SQLiteConnector(ConnectionConfig(name="t", type="sqlite"), {"path": str(path), "database": str(path)})
    try:
        assert await connector.test_connection()
        assert await connector.get_tables() == ["item"]
        assert await connector.get_row_count("item") == 3
        assert len(await connector.get_sample("item", 2)) == 2
        assert await connector.get_schema()
        assert await connector.get_profiling_metrics("item")
        assert len(await connector.execute_query("SELECT * FROM item")) == 3
    finally:
        await connector.close()
