"""Snowflake connector."""

from __future__ import annotations

import logging
import os
from typing import Any

import pandas as pd

from .base import BaseConnector, BudgetExceededError, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class SnowflakeConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._conn = None

    def _connect_params(self) -> dict:
        password_env = self._raw.get("password_env")
        password = os.environ.get(password_env) if password_env else None
        return {
            "account": self._raw["account"],
            "user": self._raw.get("username", ""),
            "password": password or "",
            "warehouse": self._raw.get("warehouse", ""),
            "database": self._raw.get("database", ""),
            "role": self._raw.get("role", "PUBLIC"),
        }

    async def _get_conn(self):
        if self._conn is None:
            import snowflake.connector

            self._conn = snowflake.connector.connect(**self._connect_params())
        return self._conn

    async def test_connection(self) -> bool:
        conn = await self._get_conn()
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1")
            return bool(cur.fetchone()[0] == 1)
        finally:
            cur.close()

    async def get_schema(self) -> dict:
        conn = await self._get_conn()
        cur = conn.cursor()
        try:
            cur.execute("SHOW TABLES")
            tables = {}
            for row in cur.fetchall():
                tname = row[1]
                cur2 = conn.cursor()
                cur2.execute(f'DESCRIBE TABLE "{tname}"')
                cols = []
                for cinfo in cur2.fetchall():
                    cols.append(
                        {
                            "column_name": cinfo[0],
                            "data_type": cinfo[1],
                            "is_nullable": cinfo[3] == "Y",
                        }
                    )
                cur2.close()
                tables[tname] = cols
            return {"database": self._raw.get("database"), "tables": tables}
        finally:
            cur.close()

    async def get_tables(self) -> list[str]:
        schema = await self.get_schema()
        return list(schema["tables"].keys())

    async def get_row_count(self, table: str) -> int:
        conn = await self._get_conn()
        cur = conn.cursor()
        try:
            cur.execute(f'SELECT COUNT(*) FROM "{table}"')
            return int(cur.fetchone()[0])
        finally:
            cur.close()

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        conn = await self._get_conn()
        cur = conn.cursor()
        try:
            cur.execute(f'SELECT * FROM "{table}" SAMPLE ({effective_limit} ROWS)')
            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()
        finally:
            cur.close()

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        self._enforce_read_only(query, budget)
        conn = await self._get_conn()
        cur = conn.cursor()
        try:
            cur.execute(query)
            rows = cur.fetchall()
            if len(rows) > budget.max_rows:
                raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
            columns = [desc[0] for desc in cur.description] if cur.description else []
            return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame()
        finally:
            cur.close()

    async def get_profiling_metrics(self, table: str) -> dict:
        conn = await self._get_conn()
        cur = conn.cursor()
        try:
            cur.execute(f'SELECT COUNT(*) FROM "{table}"')
            total_rows = cur.fetchone()[0]
            cur.execute(f'DESCRIBE TABLE "{table}"')
            columns = [(r[0], r[1]) for r in cur.fetchall()]

            metrics: dict[str, Any] = {"table": table, "total_rows": total_rows, "columns": {}}
            for cname, dtype in columns:
                cur.execute(f'SELECT COUNT(*) FROM "{table}" WHERE "{cname}" IS NULL')
                null_count = cur.fetchone()[0]
                cur.execute(f'SELECT COUNT(DISTINCT "{cname}") FROM "{table}"')
                distinct_count = cur.fetchone()[0]
                col_metrics: dict[str, Any] = {
                    "data_type": dtype,
                    "null_count": null_count,
                    "distinct_count": distinct_count,
                }
                if any(t in dtype.upper() for t in ("NUMBER", "INT", "FLOAT", "DECIMAL")):
                    cur.execute(
                        f'SELECT AVG("{cname}"), STDDEV("{cname}"), MIN("{cname}"), MAX("{cname}") FROM "{table}"'
                    )
                    stats = cur.fetchone()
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
            return metrics
        finally:
            cur.close()

    async def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
