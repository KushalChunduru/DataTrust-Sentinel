"""SQLite connector."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .base import BaseConnector, BudgetExceededError, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class SQLiteConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._conn: Any = None

    async def _get_conn(self):
        if self._conn is None:
            import aiosqlite

            self._conn = await aiosqlite.connect(self._raw["path"])
        return self._conn

    async def test_connection(self) -> bool:
        conn = await self._get_conn()
        async with conn.execute("SELECT 1") as cursor:
            row = await cursor.fetchone()
            return row is not None and row[0] == 1

    async def get_schema(self) -> dict:
        conn = await self._get_conn()
        async with conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name") as cursor:
            table_names = [row[0] for row in await cursor.fetchall()]
        tables: dict[str, list] = {}
        for tname in table_names:
            async with conn.execute(f'PRAGMA table_info("{tname}")') as cursor:
                cols = []
                for row in await cursor.fetchall():
                    cols.append(
                        {
                            "column_name": row[1],
                            "data_type": row[2],
                            "is_nullable": not row[3],
                            "ordinal_position": row[0],
                        }
                    )
                tables[tname] = cols
        return {"path": self._raw["path"], "tables": tables}

    async def get_tables(self) -> list[str]:
        schema = await self.get_schema()
        return list(schema["tables"].keys())

    async def get_row_count(self, table: str) -> int:
        conn = await self._get_conn()
        async with conn.execute(f'SELECT COUNT(*) FROM "{table}"') as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        conn = await self._get_conn()
        async with conn.execute(f'SELECT * FROM "{table}" LIMIT ?', (effective_limit,)) as cursor:
            rows = await cursor.fetchall()
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
        return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        self._enforce_read_only(query, budget)
        conn = await self._get_conn()
        async with conn.execute(query) as cursor:
            rows = await cursor.fetchall()
            if len(rows) > budget.max_rows:
                raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
        return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()

    async def get_profiling_metrics(self, table: str) -> dict:
        conn = await self._get_conn()
        async with conn.execute(f'SELECT COUNT(*) FROM "{table}"') as cursor:
            total_rows = (await cursor.fetchone())[0]
        async with conn.execute(f'PRAGMA table_info("{table}")') as cursor:
            columns = [(row[1], row[2]) for row in await cursor.fetchall()]

        metrics: dict[str, Any] = {"table": table, "total_rows": total_rows, "columns": {}}
        for cname, dtype in columns:
            async with conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE "{cname}" IS NULL') as cursor:
                null_count = (await cursor.fetchone())[0]
            async with conn.execute(f'SELECT COUNT(DISTINCT "{cname}") FROM "{table}"') as cursor:
                distinct_count = (await cursor.fetchone())[0]
            col_metrics: dict[str, Any] = {
                "data_type": dtype,
                "null_count": null_count,
                "distinct_count": distinct_count,
            }
            if dtype.upper() in ("INTEGER", "REAL", "NUMERIC", "FLOAT", "DOUBLE"):
                async with conn.execute(
                    f'SELECT AVG("{cname}"), NULLIF(0,0), MIN("{cname}"), MAX("{cname}") FROM "{table}"'
                ) as cursor:
                    stats = await cursor.fetchone()
                    if stats:
                        col_metrics.update(
                            {
                                "mean": float(stats[0]) if stats[0] else None,
                                "min": str(stats[2]) if stats[2] is not None else None,
                                "max": str(stats[3]) if stats[3] is not None else None,
                            }
                        )
            metrics["columns"][cname] = col_metrics
        return metrics

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None
