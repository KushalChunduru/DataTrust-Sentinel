"""MySQL connector."""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

import pandas as pd

from .base import BaseConnector, BudgetExceededError, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class MySQLConnector(BaseConnector):

    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._pool = None

    async def _get_pool(self):
        if self._pool is None:
            import aiomysql

            password_env = self._raw.get("password_env")
            password = os.environ.get(password_env) if password_env else ""
            self._pool = await aiomysql.create_pool(
                host=self._raw.get("host", "localhost"),
                port=self._raw.get("port", 3306),
                user=self._raw.get("username", "root"),
                password=password,
                db=self._raw.get("database", ""),
                minsize=1,
                maxsize=5,
            )
        return self._pool

    async def test_connection(self) -> bool:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                result = await cur.fetchone()
                return result is not None and result[0] == 1

    async def get_schema(self) -> dict:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, IS_NULLABLE, ORDINAL_POSITION "
                    "FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = %s "
                    "ORDER BY TABLE_NAME, ORDINAL_POSITION",
                    (self._raw.get("database", ""),),
                )
                rows = await cur.fetchall()
        tables: dict[str, list] = {}
        for tname, cname, dtype, nullable, pos in rows:
            tables.setdefault(tname, []).append({
                "column_name": cname,
                "data_type": dtype,
                "is_nullable": nullable == "YES",
                "ordinal_position": pos,
            })
        return {"database": self._raw.get("database"), "tables": tables}

    async def get_tables(self) -> list[str]:
        schema = await self.get_schema()
        return list(schema["tables"].keys())

    async def get_row_count(self, table: str) -> int:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(f"SELECT COUNT(*) FROM `{table}`")
                result = await cur.fetchone()
                return result[0] if result else 0

    async def get_sample(
        self, table: str, limit: int = 100, budget: QueryBudget | None = None
    ) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await asyncio.wait_for(
                    cur.execute(f"SELECT * FROM `{table}` LIMIT %s", (effective_limit,)),
                    timeout=budget.max_seconds,
                )
                rows = await cur.fetchall()
                columns = [d[0] for d in cur.description] if cur.description else []
        return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()

    async def execute_query(
        self, query: str, budget: QueryBudget | None = None
    ) -> pd.DataFrame:
        budget = budget or QueryBudget()
        self._enforce_read_only(query, budget)
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await asyncio.wait_for(
                    cur.execute(query),
                    timeout=budget.max_seconds,
                )
                rows = await cur.fetchall()
                if len(rows) > budget.max_rows:
                    raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
                columns = [d[0] for d in cur.description] if cur.description else []
        return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()

    async def get_profiling_metrics(self, table: str) -> dict:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(f"SELECT COUNT(*) FROM `{table}`")
                total_rows = (await cur.fetchone())[0]

                await cur.execute(
                    "SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
                    "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s ORDER BY ORDINAL_POSITION",
                    (self._raw.get("database", ""), table),
                )
                columns = await cur.fetchall()

                metrics: dict[str, Any] = {"table": table, "total_rows": total_rows, "columns": {}}
                for cname, dtype in columns:
                    await cur.execute(f"SELECT COUNT(*) FROM `{table}` WHERE `{cname}` IS NULL")
                    null_count = (await cur.fetchone())[0]
                    await cur.execute(f"SELECT COUNT(DISTINCT `{cname}`) FROM `{table}`")
                    distinct_count = (await cur.fetchone())[0]
                    col_metrics: dict[str, Any] = {
                        "data_type": dtype,
                        "null_count": null_count,
                        "distinct_count": distinct_count,
                    }
                    if dtype in ("int", "bigint", "smallint", "decimal", "float", "double"):
                        await cur.execute(
                            f"SELECT AVG(`{cname}`) AS mean_val, STDDEV(`{cname}`) AS stddev_val, "
                            f"MIN(`{cname}`) AS min_val, MAX(`{cname}`) AS max_val FROM `{table}`"
                        )
                        stats = await cur.fetchone()
                        if stats:
                            col_metrics.update({
                                "mean": float(stats[0]) if stats[0] else None,
                                "stddev": float(stats[1]) if stats[1] else None,
                                "min": str(stats[2]) if stats[2] is not None else None,
                                "max": str(stats[3]) if stats[3] is not None else None,
                            })
                    metrics["columns"][cname] = col_metrics
        return metrics

    async def close(self) -> None:
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()
            self._pool = None
