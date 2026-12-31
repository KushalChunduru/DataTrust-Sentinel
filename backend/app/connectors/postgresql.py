"""PostgreSQL / Fujitsu Enterprise Postgres connector."""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

import pandas as pd

from .base import BaseConnector, BudgetExceededError, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)

SOURCE_SECRET_PREFIX = "DTS_SOURCE_"


class PostgreSQLConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._pool = None

    def _dsn(self) -> str:
        host = self._raw.get("host", "localhost")
        port = self._raw.get("port", 5432)
        database = self._raw.get("database", "postgres")
        username = self._raw.get("username", "postgres")
        password_env = self._raw.get("password_env")
        # Source settings are user input: only variables set aside for sources may be read,
        # or a source pointed at a hostile host could collect any secret in the environment.
        if password_env and not str(password_env).startswith(SOURCE_SECRET_PREFIX):
            raise ValueError(f"password_env must name a variable starting with {SOURCE_SECRET_PREFIX}")
        password = os.environ.get(password_env) if password_env else None
        ssl = self._raw.get("ssl", False)
        dsn = f"postgresql://{username}"
        if password:
            dsn += f":{password}"
        dsn += f"@{host}:{port}/{database}"
        if ssl:
            dsn += "?sslmode=require"
        return dsn

    async def _get_pool(self):
        if self._pool is None:
            import asyncpg

            self._pool = await asyncpg.create_pool(self._dsn(), min_size=1, max_size=5)
        return self._pool

    async def test_connection(self) -> bool:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            result = await conn.fetchval("SELECT 1")
            return bool(result == 1)

    async def get_schema(self) -> dict:
        schema_name = self._raw.get("options", {}).get("schema", "public")
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT table_name, column_name, data_type, is_nullable,
                       column_default, ordinal_position
                FROM information_schema.columns
                WHERE table_schema = $1
                ORDER BY table_name, ordinal_position
                """,
                schema_name,
            )
        tables: dict[str, list] = {}
        for row in rows:
            tname = row["table_name"]
            tables.setdefault(tname, []).append(
                {
                    "column_name": row["column_name"],
                    "data_type": row["data_type"],
                    "is_nullable": row["is_nullable"] == "YES",
                    "default": row["column_default"],
                    "ordinal_position": row["ordinal_position"],
                }
            )
        return {"schema": schema_name, "tables": tables}

    async def get_tables(self) -> list[str]:
        schema = await self.get_schema()
        return list(schema["tables"].keys())

    async def get_row_count(self, table: str) -> int:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            # Use pg_class for approximate count (fast)
            row = await conn.fetchrow(
                """
                SELECT reltuples::bigint AS estimate
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.relname = $1 AND n.nspname = $2
                """,
                table,
                self._raw.get("options", {}).get("schema", "public"),
            )
            if row and row["estimate"] >= 0:
                return int(row["estimate"])
            # Fall back to exact count
            count = await conn.fetchval(f'SELECT COUNT(*) FROM "{table}"')
            return int(count)

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await asyncio.wait_for(
                conn.fetch(f'SELECT * FROM "{table}" TABLESAMPLE SYSTEM(1) LIMIT $1', effective_limit),
                timeout=budget.max_seconds,
            )
            if not rows:
                # Block sampling can select no block at all on a small table.
                rows = await asyncio.wait_for(
                    conn.fetch(f'SELECT * FROM "{table}" LIMIT $1', effective_limit),
                    timeout=budget.max_seconds,
                )
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame([dict(r) for r in rows])

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        self._enforce_read_only(query, budget)
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await asyncio.wait_for(
                conn.fetch(query),
                timeout=budget.max_seconds,
            )
            if len(rows) > budget.max_rows:
                raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame([dict(r) for r in rows])

    async def get_profiling_metrics(self, table: str) -> dict:
        schema_name = self._raw.get("options", {}).get("schema", "public")
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            columns = await conn.fetch(
                """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = $1 AND table_name = $2
                ORDER BY ordinal_position
                """,
                schema_name,
                table,
            )
            total_rows = await conn.fetchval(f'SELECT COUNT(*) FROM "{table}"')

            metrics = {"table": table, "total_rows": total_rows, "columns": {}}
            for col in columns:
                cname = col["column_name"]
                dtype = col["data_type"]
                col_metrics: dict[str, Any] = {
                    "data_type": dtype,
                    "null_count": await conn.fetchval(f'SELECT COUNT(*) FROM "{table}" WHERE "{cname}" IS NULL'),
                    "distinct_count": await conn.fetchval(f'SELECT COUNT(DISTINCT "{cname}") FROM "{table}"'),
                }
                if dtype in ("integer", "bigint", "smallint", "numeric", "real", "double precision"):
                    stats = await conn.fetchrow(
                        f'SELECT AVG("{cname}")::float AS mean, STDDEV("{cname}")::float AS stddev, '
                        f'MIN("{cname}")::text AS min_val, MAX("{cname}")::text AS max_val '
                        f'FROM "{table}"'
                    )
                    if stats:
                        col_metrics.update(
                            {
                                "mean": stats["mean"],
                                "stddev": stats["stddev"],
                                "min": stats["min_val"],
                                "max": stats["max_val"],
                            }
                        )
                metrics["columns"][cname] = col_metrics
        return metrics

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None
