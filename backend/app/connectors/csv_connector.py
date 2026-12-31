"""Local CSV/TSV file connector."""

from __future__ import annotations

import glob
import logging
import os
from typing import Any

import pandas as pd

from .base import BaseConnector, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class CSVConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config

    def _base_path(self) -> str:
        return str(self._raw.get("path", "."))

    def _delimiter(self) -> str:
        return str(self._raw.get("options", {}).get("delimiter", ","))

    def _encoding(self) -> str:
        return str(self._raw.get("options", {}).get("encoding", "utf-8"))

    async def test_connection(self) -> bool:
        return os.path.isdir(self._base_path())

    async def get_schema(self) -> dict:
        tables = await self.get_tables()
        schema: dict[str, list] = {}
        for table in tables:
            try:
                df = pd.read_csv(
                    os.path.join(self._base_path(), table),
                    nrows=0,
                    delimiter=self._delimiter(),
                    encoding=self._encoding(),
                )
                cols = []
                for i, (col, dtype) in enumerate(df.dtypes.items()):
                    cols.append(
                        {
                            "column_name": col,
                            "data_type": str(dtype),
                            "is_nullable": True,
                            "ordinal_position": i,
                        }
                    )
                schema[table] = cols
            except Exception as e:
                logger.warning("Failed to read schema for %s: %s", table, e)
        return {"path": self._base_path(), "tables": schema}

    async def get_tables(self) -> list[str]:
        base = self._base_path()
        files = glob.glob(os.path.join(base, "*.csv")) + glob.glob(os.path.join(base, "*.tsv"))
        return [os.path.basename(f) for f in files]

    async def get_row_count(self, table: str) -> int:
        filepath = os.path.join(self._base_path(), table)
        count = 0
        with open(filepath, encoding=self._encoding()) as f:
            for _ in f:
                count += 1
        return max(0, count - 1)  # subtract header

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        filepath = os.path.join(self._base_path(), table)
        return pd.read_csv(
            filepath,
            nrows=effective_limit,
            delimiter=self._delimiter(),
            encoding=self._encoding(),
        )

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        raise NotImplementedError("CSV connector does not support SQL queries. Use get_sample() to read files.")

    async def get_profiling_metrics(self, table: str) -> dict:
        filepath = os.path.join(self._base_path(), table)
        df = pd.read_csv(filepath, delimiter=self._delimiter(), encoding=self._encoding())
        total_rows = len(df)
        metrics: dict[str, Any] = {"table": table, "total_rows": total_rows, "columns": {}}
        for col in df.columns:
            col_metrics: dict[str, Any] = {
                "data_type": str(df[col].dtype),
                "null_count": int(df[col].isna().sum()),
                "distinct_count": int(df[col].nunique()),
            }
            if pd.api.types.is_numeric_dtype(df[col]):
                col_metrics.update(
                    {
                        "mean": float(df[col].mean()) if not df[col].isna().all() else None,
                        "stddev": float(df[col].std()) if not df[col].isna().all() else None,
                        "min": str(df[col].min()) if not df[col].isna().all() else None,
                        "max": str(df[col].max()) if not df[col].isna().all() else None,
                    }
                )
            metrics["columns"][col] = col_metrics
        return metrics
