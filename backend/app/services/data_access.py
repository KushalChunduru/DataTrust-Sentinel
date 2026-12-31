"""Data access for quality checks: live sources, profiling snapshots and column names.

Checks that need row-level data go through a ``LiveSource``. File uploads are read
with pandas; PostgreSQL sources are queried inside a read-only transaction.
"""

from __future__ import annotations

import asyncio
import re
import sqlite3
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.base import BudgetExceededError, ConnectionConfig, QueryBudget
from app.models.asset import Asset, SchemaSnapshot
from app.models.job import Job, ScanJob
from app.models.source import Source
from app.services.profiler import profile_dataframe

FILE_SUFFIXES = {".csv", ".tsv", ".parquet"}


class LiveSource(ABC):
    """Row-level access to the data behind one asset."""

    @abstractmethod
    async def pattern_counts(self, column: str, pattern: str, budget: QueryBudget) -> tuple[int, int]:
        """Return (non-null values, values matching the regular expression)."""

    @abstractmethod
    async def distinct_values(self, column: str, budget: QueryBudget) -> list[Any]:
        ...

    @abstractmethod
    async def min_max(self, column: str, budget: QueryBudget) -> tuple[Any, Any]:
        ...

    @abstractmethod
    async def orphan_count(
        self, column: str, target: "Asset", target_column: str, budget: QueryBudget
    ) -> int:
        ...

    @abstractmethod
    async def run_select(self, query: str, budget: QueryBudget) -> pd.DataFrame:
        """Run an already vetted SELECT with writes disabled."""


def read_file(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path, sep="\t" if suffix == ".tsv" else ",")


def file_path_of(source: Source | None) -> Path | None:
    path = (source.connection_params or {}).get("path") if source else None
    if not path:
        return None
    candidate = Path(path)
    if candidate.suffix.lower() in FILE_SUFFIXES and candidate.is_file():
        return candidate
    return None


class FileSource(LiveSource):
    def __init__(self, path: Path, table_name: str) -> None:
        self.path = path
        self.table_name = table_name
        self._frame: pd.DataFrame | None = None

    async def frame(self) -> pd.DataFrame:
        if self._frame is None:
            self._frame = await asyncio.to_thread(read_file, self.path)
        return self._frame

    async def _series(self, column: str) -> pd.Series:
        df = await self.frame()
        if column not in df.columns:
            raise ValueError(f"Column '{column}' not found in data")
        return df[column].dropna()

    async def pattern_counts(self, column, pattern, budget):
        series = await self._series(column)
        regex = re.compile(pattern)

        def count() -> int:
            return int(series.astype(str).map(lambda v: regex.search(v) is not None).sum())

        matched = await asyncio.wait_for(asyncio.to_thread(count), timeout=budget.max_seconds)
        return len(series), matched

    async def distinct_values(self, column, budget):
        return (await self._series(column)).unique().tolist()

    async def min_max(self, column, budget):
        series = await self._series(column)
        if series.empty:
            return None, None
        return series.min(), series.max()

    async def orphan_count(self, column, target, target_column, budget):
        raise NotImplementedError("use orphan_count_between_frames")

    async def run_select(self, query, budget):
        df = await self.frame()
        return await asyncio.to_thread(_sqlite_select, df, self.table_name, query, budget)


def _sqlite_select(df: pd.DataFrame, table_name: str, query: str, budget: QueryBudget) -> pd.DataFrame:
    """Evaluate a SELECT against a throwaway in-memory copy of the file."""
    conn = sqlite3.connect(":memory:")
    try:
        df.to_sql(table_name, conn, index=False)
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
        conn.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
        deadline = time.monotonic() + budget.max_seconds
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)
        cursor = conn.execute(query)
        rows = cursor.fetchmany(budget.max_rows + 1)
        if len(rows) > budget.max_rows:
            raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
        return pd.DataFrame(rows, columns=[d[0] for d in cursor.description])
    finally:
        conn.close()


def quote_ident(name: str) -> str:
    """Quote a (possibly schema-qualified) SQL identifier."""
    if not name or "\x00" in name:
        raise ValueError("Invalid identifier")
    return ".".join('"' + part.replace('"', '""') + '"' for part in name.split("."))


class PostgresSource(LiveSource):
    def __init__(self, raw_config: dict[str, Any], table: str) -> None:
        from app.connectors.postgresql import PostgreSQLConnector

        self._connector = PostgreSQLConnector(ConnectionConfig(name="quality", type="postgresql"), raw_config)
        self.table = table

    async def _fetch(self, query: str, budget: QueryBudget, *args: Any) -> list[Any]:
        pool = await self._connector._get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction(readonly=True):
                await conn.execute(f"SET LOCAL statement_timeout = {int(budget.max_seconds * 1000)}")
                cursor = await conn.cursor(query, *args)
                rows = await cursor.fetch(budget.max_rows + 1)
        if len(rows) > budget.max_rows:
            raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
        return rows

    async def pattern_counts(self, column, pattern, budget):
        col = quote_ident(column)
        rows = await self._fetch(
            f"SELECT COUNT({col}) AS total, COUNT(*) FILTER (WHERE {col}::text ~ $1) AS matched "
            f"FROM {quote_ident(self.table)}",
            budget,
            pattern,
        )
        return int(rows[0]["total"]), int(rows[0]["matched"])

    async def distinct_values(self, column, budget):
        col = quote_ident(column)
        rows = await self._fetch(
            f"SELECT DISTINCT {col} AS v FROM {quote_ident(self.table)} WHERE {col} IS NOT NULL", budget
        )
        return [r["v"] for r in rows]

    async def min_max(self, column, budget):
        col = quote_ident(column)
        rows = await self._fetch(f"SELECT MIN({col}) AS lo, MAX({col}) AS hi FROM {quote_ident(self.table)}", budget)
        return rows[0]["lo"], rows[0]["hi"]

    async def orphan_count(self, column, target, target_column, budget):
        col, ref = quote_ident(column), quote_ident(target_column)
        rows = await self._fetch(
            f"SELECT COUNT(*) AS orphans FROM {quote_ident(self.table)} s "
            f"WHERE s.{col} IS NOT NULL AND NOT EXISTS "
            f"(SELECT 1 FROM {quote_ident(target.fully_qualified_name)} t WHERE t.{ref} = s.{col})",
            budget,
        )
        return int(rows[0]["orphans"])

    async def run_select(self, query, budget):
        return pd.DataFrame([dict(r) for r in await self._fetch(query, budget)])

    async def close(self) -> None:
        await self._connector.close()


async def get_live_source(db: AsyncSession, asset: Asset) -> LiveSource | None:
    source = await db.get(Source, asset.source_id)
    if source is None:
        return None
    path = file_path_of(source)
    if path:
        return FileSource(path, asset.name)
    if source.source_type in ("postgresql", "postgres"):
        return PostgresSource(source.connection_params or {}, asset.fully_qualified_name)
    return None


async def find_asset(db: AsyncSession, org_id: uuid.UUID, reference: str) -> Asset | None:
    """Resolve a table reference (name or fully qualified name) within one organisation."""
    result = await db.execute(
        select(Asset)
        .join(Source, Source.id == Asset.source_id)
        .where(Source.org_id == org_id, (Asset.fully_qualified_name == reference) | (Asset.name == reference))
        .order_by(Asset.created_at.desc())
        .limit(1)
    )
    return result.scalars().first()


async def profile_asset(db: AsyncSession, asset: Asset) -> dict[str, Any] | None:
    """Profile the current data of a file-backed asset, or None if there is no file."""
    path = file_path_of(await db.get(Source, asset.source_id))
    if path is None:
        return None
    return await asyncio.to_thread(lambda: profile_dataframe(read_file(path)))


async def recent_snapshots(db: AsyncSession, asset_id: uuid.UUID, limit: int = 2) -> list[SchemaSnapshot]:
    """Latest profiling snapshots, newest first."""
    result = await db.execute(
        select(SchemaSnapshot)
        .where(SchemaSnapshot.asset_id == asset_id)
        .order_by(SchemaSnapshot.captured_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def save_snapshot(
    db: AsyncSession, org_id: uuid.UUID, asset: Asset, profile: dict[str, Any], schema_hash: str
) -> SchemaSnapshot:
    from datetime import datetime, timezone

    job = Job(org_id=org_id, job_type="scan", status="completed")
    db.add(job)
    await db.flush()
    scan = ScanJob(source_id=asset.source_id, job_id=job.id, scope=asset.fully_qualified_name, assets_discovered=1)
    db.add(scan)
    await db.flush()
    snapshot = SchemaSnapshot(
        asset_id=asset.id,
        scan_job_id=scan.id,
        schema_hash=schema_hash,
        columns_json=profile,
        captured_at=datetime.now(timezone.utc),
    )
    db.add(snapshot)
    await db.flush()
    return snapshot
