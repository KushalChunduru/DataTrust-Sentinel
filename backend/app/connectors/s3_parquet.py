"""S3/MinIO Parquet/CSV file connector."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .base import BaseConnector, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class S3ParquetConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._s3 = None

    def _get_s3(self):
        if self._s3 is None:
            import boto3

            session_kwargs: dict[str, Any] = {}
            if self._raw.get("aws_profile"):
                session_kwargs["profile_name"] = self._raw["aws_profile"]
            session = boto3.Session(**session_kwargs)
            client_kwargs: dict[str, Any] = {}
            if self._raw.get("endpoint_url"):
                client_kwargs["endpoint_url"] = self._raw["endpoint_url"]
            self._s3 = session.client("s3", **client_kwargs)
        return self._s3

    def _bucket(self) -> str:
        return str(self._raw["bucket"])

    def _prefix(self) -> str:
        return str(self._raw.get("prefix", ""))

    def _format(self) -> str:
        return str(self._raw.get("format", "parquet"))

    async def test_connection(self) -> bool:
        s3 = self._get_s3()
        s3.head_bucket(Bucket=self._bucket())
        return True

    async def get_schema(self) -> dict:
        tables = await self.get_tables()
        schema: dict[str, list] = {}
        for table in tables[:50]:  # limit discovery
            try:
                df = await self.get_sample(table, limit=1)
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
        return {"bucket": self._bucket(), "tables": schema}

    async def get_tables(self) -> list[str]:
        s3 = self._get_s3()
        paginator = s3.get_paginator("list_objects_v2")
        fmt = self._format()
        ext_map = {"parquet": ".parquet", "csv": ".csv", "json": ".json"}
        ext = ext_map.get(fmt, f".{fmt}")
        tables = []
        for page in paginator.paginate(Bucket=self._bucket(), Prefix=self._prefix()):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if key.endswith(ext):
                    tables.append(key)
        return tables

    async def get_row_count(self, table: str) -> int:
        df = await self._read_file(table, columns=[])
        return len(df)

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        df = await self._read_file(table)
        return df.head(effective_limit)

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        raise NotImplementedError("S3 connector does not support SQL queries. Use get_sample() to read files.")

    async def get_profiling_metrics(self, table: str) -> dict:
        df = await self._read_file(table)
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

    async def _read_file(self, key: str, columns: list[str] | None = None) -> pd.DataFrame:
        import io

        s3 = self._get_s3()
        response = s3.get_object(Bucket=self._bucket(), Key=key)
        body = response["Body"].read()
        fmt = self._format()
        if fmt == "parquet":
            import pyarrow.parquet as pq

            table = pq.read_table(io.BytesIO(body), columns=columns)
            return table.to_pandas()
        elif fmt == "csv":
            return pd.read_csv(io.BytesIO(body), usecols=columns or None)
        elif fmt == "json":
            return pd.read_json(io.BytesIO(body), lines=True)
        else:
            raise ValueError(f"Unsupported format: {fmt}")

    async def close(self) -> None:
        self._s3 = None
