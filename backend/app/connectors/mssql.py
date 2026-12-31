"""Microsoft SQL Server connector."""

from __future__ import annotations

import logging
import os
from typing import Any

import pandas as pd

from .base import BaseConnector, BudgetExceededError, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class MSSQLConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._conn = None

    def _connection_string(self) -> str:
        host = self._raw.get("host", "localhost")
        port = self._raw.get("port", 1433)
        database = self._raw.get("database", "master")
        username = self._raw.get("username", "sa")
        password_env = self._raw.get("password_env")
        password = os.environ.get(password_env) if password_env else ""
        driver = self._raw.get("driver", "ODBC Driver 18 for SQL Server")
        return (
            f"DRIVER={{{driver}}};"
            f"SERVER={host},{port};"
            f"DATABASE={database};"
            f"UID={username};"
            f"PWD={password};"
            "TrustServerCertificate=yes"
        )

    async def _get_conn(self):
        if self._conn is None:
            import aioodbc

            self._conn = await aioodbc.connect(dsn=self._connection_string())
        return self._conn

    async def test_connection(self) -> bool:
        conn = await self._get_conn()
        cur = await conn.cursor()
        try:
            await cur.execute("SELECT 1")
            row = await cur.fetchone()
            return row is not None and row[0] == 1
        finally:
            await cur.close()

    async def get_schema(self) -> dict:
        conn = await self._get_conn()
        cur = await conn.cursor()
        try:
            await cur.execute(
                "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, IS_NULLABLE, ORDINAL_POSITION "
                "FROM INFORMATION_SCHEMA.COLUMNS ORDER BY TABLE_NAME, ORDINAL_POSITION"
            )
            rows = await cur.fetchall()
        finally:
            await cur.close()
        tables: dict[str, list] = {}
        for tname, cname, dtype, nullable, pos in rows:
            tables.setdefault(tname, []).append(
                {
                    "column_name": cname,
                    "data_type": dtype,
                    "is_nullable": nullable == "YES",
                    "ordinal_position": pos,
                }
            )
        return {"database": self._raw.get("database"), "tables": tables}

    async def get_tables(self) -> list[str]:
        schema = await self.get_schema()
        return list(schema["tables"].keys())

    async def get_row_count(self, table: str) -> int:
        conn = await self._get_conn()
        cur = await conn.cursor()
        try:
            await cur.execute(f"SELECT COUNT(*) FROM [{table}]")
            row = await cur.fetchone()
            return row[0] if row else 0
        finally:
            await cur.close()

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        conn = await self._get_conn()
        cur = await conn.cursor()
        try:
            await cur.execute(f"SELECT TOP {effective_limit} * FROM [{table}]")
            rows = await cur.fetchall()
            columns = [desc[0] for desc in cur.description] if cur.description else []
        finally:
            await cur.close()
        return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        self._enforce_read_only(query, budget)
        conn = await self._get_conn()
        cur = await conn.cursor()
        try:
            await cur.execute(query)
            rows = await cur.fetchall()
            if len(rows) > budget.max_rows:
                raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
            columns = [desc[0] for desc in cur.description] if cur.description else []
        finally:
            await cur.close()
        return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()

    async def get_profiling_metrics(self, table: str) -> dict:
        conn = await self._get_conn()
        cur = await conn.cursor()
        try:
            await cur.execute(f"SELECT COUNT(*) FROM [{table}]")
            total_rows = (await cur.fetchone())[0]
            await cur.execute(
                "SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
                "WHERE TABLE_NAME = ? ORDER BY ORDINAL_POSITION",
                table,
            )
            columns = await cur.fetchall()
            metrics: dict[str, Any] = {"table": table, "total_rows": total_rows, "columns": {}}
            for cname, dtype in columns:
                await cur.execute(f"SELECT COUNT(*) FROM [{table}] WHERE [{cname}] IS NULL")
                null_count = (await cur.fetchone())[0]
                await cur.execute(f"SELECT COUNT(DISTINCT [{cname}]) FROM [{table}]")
                distinct_count = (await cur.fetchone())[0]
                col_metrics: dict[str, Any] = {
                    "data_type": dtype,
                    "null_count": null_count,
                    "distinct_count": distinct_count,
                }
                if dtype in ("int", "bigint", "smallint", "decimal", "float", "real", "numeric"):
                    await cur.execute(
                        f"SELECT AVG(CAST([{cname}] AS FLOAT)), STDEV(CAST([{cname}] AS FLOAT)), "
                        f"MIN([{cname}]), MAX([{cname}]) FROM [{table}]"
                    )
                    stats = await cur.fetchone()
                    if stats:
                        col_metrics.update(
                            {
                                "mean": float(stats[0]) if stats[0] else None,
                                "stddev": float(stats[1]) if stats[1] else None,
                                "min": str(stats[2]) if stats[2] is not None else None,
                                "max": str(stats[3]) if stats[3] is not None else None,
                            }
                        )
                metrics["columns"][cname] = col_metrics
        finally:
            await cur.close()
        return metrics

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None
