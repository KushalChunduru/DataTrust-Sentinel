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
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.connectors.base import BudgetExceededError, ConnectionConfig, QueryBudget
from app.metrics import active_connections
from app.models.asset import Asset, SchemaSnapshot
from app.models.job import Job, ScanJob
from app.models.source import Source
from app.services.incremental_profiler import merge_profiles
from app.services.profiler import profile_dataframe
from app.services.sampler import sample_for_profiling

FILE_SUFFIXES = {".csv", ".tsv", ".parquet"}


class LiveSource(ABC):
    """Row-level access to the data behind one asset."""

    @abstractmethod
    async def pattern_counts(self, column: str, pattern: str, budget: QueryBudget) -> tuple[int, int]:
        """Return (non-null values, values matching the regular expression)."""

    @abstractmethod
    async def distinct_values(self, column: str, budget: QueryBudget) -> list[Any]: ...

    @abstractmethod
    async def min_max(self, column: str, budget: QueryBudget) -> tuple[Any, Any]: ...

    @abstractmethod
    async def orphan_count(self, column: str, target: Asset, target_column: str, budget: QueryBudget) -> int: ...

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
    candidate = Path(path).resolve()
    # connection_params is user input: only files the platform received as uploads are read.
    if not candidate.is_relative_to(Path(settings.UPLOAD_DIR).resolve()):
        return None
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

    async def pattern_counts(self, column: str, pattern: str, budget: QueryBudget) -> tuple[int, int]:
        series = await self._series(column)
        regex = re.compile(pattern)

        def count() -> int:
            return int(series.astype(str).map(lambda v: regex.search(v) is not None).sum())

        matched = await asyncio.wait_for(asyncio.to_thread(count), timeout=budget.max_seconds)
        return len(series), matched

    async def distinct_values(self, column: str, budget: QueryBudget) -> list[Any]:
        return list((await self._series(column)).unique().tolist())

    async def min_max(self, column: str, budget: QueryBudget) -> tuple[Any, Any]:
        series = await self._series(column)
        if series.empty:
            return None, None
        return series.min(), series.max()

    async def orphan_count(self, column: str, target: Asset, target_column: str, budget: QueryBudget) -> int:
        raise NotImplementedError("use orphan_count_between_frames")

    async def run_select(self, query: str, budget: QueryBudget) -> pd.DataFrame:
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
        self._counted = False

    async def _fetch(self, query: str, budget: QueryBudget, *args: Any) -> list[Any]:
        pool = await self._connector._get_pool()
        if not self._counted:
            active_connections.labels("postgresql").inc()
            self._counted = True
        async with pool.acquire() as conn, conn.transaction(readonly=True):
            await conn.execute(f"SET LOCAL statement_timeout = {int(budget.max_seconds * 1000)}")
            cursor = await conn.cursor(query, *args)
            rows = await cursor.fetch(budget.max_rows + 1)
        if len(rows) > budget.max_rows:
            raise BudgetExceededError("max_rows", budget.max_rows, len(rows))
        return list(rows)

    async def pattern_counts(self, column: str, pattern: str, budget: QueryBudget) -> tuple[int, int]:
        col = quote_ident(column)
        rows = await self._fetch(
            f"SELECT COUNT({col}) AS total, COUNT(*) FILTER (WHERE {col}::text ~ $1) AS matched "
            f"FROM {quote_ident(self.table)}",
            budget,
            pattern,
        )
        return int(rows[0]["total"]), int(rows[0]["matched"])

    async def distinct_values(self, column: str, budget: QueryBudget) -> list[Any]:
        col = quote_ident(column)
        rows = await self._fetch(
            f"SELECT DISTINCT {col} AS v FROM {quote_ident(self.table)} WHERE {col} IS NOT NULL", budget
        )
        return [r["v"] for r in rows]

    async def min_max(self, column: str, budget: QueryBudget) -> tuple[Any, Any]:
        col = quote_ident(column)
        rows = await self._fetch(f"SELECT MIN({col}) AS lo, MAX({col}) AS hi FROM {quote_ident(self.table)}", budget)
        return rows[0]["lo"], rows[0]["hi"]

    async def orphan_count(self, column: str, target: Asset, target_column: str, budget: QueryBudget) -> int:
        col, ref = quote_ident(column), quote_ident(target_column)
        rows = await self._fetch(
            f"SELECT COUNT(*) AS orphans FROM {quote_ident(self.table)} s "
            f"WHERE s.{col} IS NOT NULL AND NOT EXISTS "
            f"(SELECT 1 FROM {quote_ident(target.fully_qualified_name)} t WHERE t.{ref} = s.{col})",
            budget,
        )
        return int(rows[0]["orphans"])

    async def run_select(self, query: str, budget: QueryBudget) -> pd.DataFrame:
        return pd.DataFrame([dict(r) for r in await self._fetch(query, budget)])

    async def close(self) -> None:
        await self._connector.close()
        if self._counted:
            active_connections.labels("postgresql").dec()
            self._counted = False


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


async def profile_asset(
    db: AsyncSession, asset: Asset, previous: dict[str, Any] | None = None, incremental: bool = False
) -> dict[str, Any] | None:
    """Profile the asset's current data, or None if there is nothing this platform can read.

    ``incremental`` profiles only the rows added since ``previous`` and merges the two.
    """
    source = await db.get(Source, asset.source_id)
    if source is None:
        return None
    path = file_path_of(source)
    if incremental and previous and path is None and source.source_type in ("postgresql", "postgres"):
        merged = await _profile_changes(source, asset, previous)
        if merged is not None:
            return merged
    if path is not None:
        frame = await asyncio.to_thread(read_file, path)
        total = len(frame)
    elif source.source_type in ("postgresql", "postgres") and (source.connection_params or {}).get("host"):
        frame, total = await _read_postgres(source, asset)
    else:
        return None

    mode = "full"
    if incremental and previous and previous.get("row_count", 0) <= total == len(frame):
        frame = frame.iloc[previous["row_count"] :]
        mode = "incremental"

    def run() -> dict[str, Any]:
        sample, method = sample_for_profiling(
            frame, settings.PROFILING_SAMPLE_THRESHOLD, settings.PROFILING_SAMPLE_SIZE
        )
        profile = profile_dataframe(sample)
        sampled = method != "full" or (mode == "full" and len(sample) < total)
        profile.update(mode="sampled" if sampled else mode, sampling_method=method, sample_size=len(sample))
        if sampled:
            _extrapolate(profile, total if mode == "full" else len(frame))
        return profile

    profile = await asyncio.to_thread(run)
    if mode == "incremental" and previous:
        profile = merge_profiles(previous, profile)
    return profile


def _watermark(previous: dict[str, Any]) -> tuple[str, Any] | None:
    """How to find the rows that arrived since ``previous``: a WHERE clause and its argument."""
    columns = {c["column_name"]: c for c in previous.get("columns", [])}
    if "updated_at" in columns and previous.get("profiled_at"):
        return '"updated_at" > $1::timestamptz', datetime.fromisoformat(previous["profiled_at"])
    key = columns.get("id")
    if key and key.get("logical_type") in ("bigint", "integer") and key.get("max") is not None:
        return '"id" > $1::bigint', int(key["max"])
    return None


async def _profile_changes(source: Source, asset: Asset, previous: dict[str, Any]) -> dict[str, Any] | None:
    """Merge the statistics of new rows into the previous profile; None means a full scan is needed."""
    mark = _watermark(previous)
    if mark is None:
        return None
    clause, since = mark
    live = PostgresSource(source.connection_params or {}, asset.fully_qualified_name)
    size = settings.PROFILING_SAMPLE_SIZE
    try:
        table = quote_ident(asset.fully_qualified_name)
        budget = QueryBudget(max_rows=size, max_seconds=60, read_only=True)
        total = int((await live._fetch(f"SELECT COUNT(*) AS n FROM {table}", budget))[0]["n"])
        rows = await live._fetch(
            f"SELECT * FROM {table} WHERE {clause} LIMIT {int(size) + 1}", _one_more(budget), since
        )
    finally:
        await live.close()
    if total < previous.get("row_count", 0) or len(rows) > size:
        return None  # rows were deleted, or too much changed to merge: start again

    profiled_at = datetime.now(UTC).isoformat()
    if not rows:
        return {**previous, "row_count": total, "mode": "incremental", "sample_size": 0, "profiled_at": profiled_at}
    changes = profile_dataframe(pd.DataFrame([dict(r) for r in rows]))
    profile = merge_profiles(previous, changes)
    # Changed rows were counted before, so the table's own count is the truth.
    profile.update(row_count=total, sampling_method="watermark", sample_size=len(rows), profiled_at=profiled_at)
    for column in profile["columns"]:
        column["row_count"] = total
        column["null_count"] = min(column.get("null_count", 0), total)
        column["null_pct"] = round(column["null_count"] / max(total, 1) * 100, 2)
    return profile


def _one_more(budget: QueryBudget) -> QueryBudget:
    """Room for the extra row that shows a result was cut off."""
    return QueryBudget(max_rows=budget.max_rows + 1, max_seconds=budget.max_seconds, read_only=True)


def _extrapolate(profile: dict[str, Any], total: int) -> None:
    """Scale counts measured on a sample up to the whole table."""
    sample = profile["row_count"] or 1
    profile["row_count"] = total
    for column in profile["columns"]:
        column["row_count"] = total
        column["null_count"] = round(column["null_count"] * total / sample)


async def _read_postgres(source: Source, asset: Asset) -> tuple[pd.DataFrame, int]:
    live = PostgresSource(source.connection_params or {}, asset.fully_qualified_name)
    size = settings.PROFILING_SAMPLE_SIZE
    try:
        table = quote_ident(asset.fully_qualified_name)
        budget = QueryBudget(max_rows=size, max_seconds=60, read_only=True)
        counted = await live.run_select(f"SELECT COUNT(*) AS n FROM {table}", budget)
        total = int(counted["n"].iloc[0])
        # A small table is read whole; a large one is sampled inside the database.
        query = f"SELECT * FROM {table}" + (f" ORDER BY random() LIMIT {int(size)}" if total > size else "")
        return await live.run_select(query, budget), total
    finally:
        await live.close()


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
        captured_at=datetime.now(UTC),
    )
    db.add(snapshot)
    await db.flush()
    return snapshot
