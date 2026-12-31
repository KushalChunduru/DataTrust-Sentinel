"""Google BigQuery connector."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .base import BaseConnector, BudgetExceededError, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class BigQueryConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google.cloud import bigquery

            credentials_path = self._raw.get("credentials_path")
            if credentials_path:
                import os

                os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", credentials_path)
            self._client = bigquery.Client(project=self._raw["project"])
        return self._client

    async def test_connection(self) -> bool:
        client = self._get_client()
        query_job = client.query("SELECT 1")
        results = list(query_job.result())
        return len(results) == 1

    async def get_schema(self) -> dict:
        client = self._get_client()
        dataset_id = self._raw.get("dataset")
        datasets = [client.dataset(dataset_id)] if dataset_id else list(client.list_datasets())
        tables_dict: dict[str, list] = {}
        for ds in datasets:
            ds_ref = ds.reference if hasattr(ds, "reference") else ds
            for table in client.list_tables(ds_ref):
                full_name = f"{ds_ref.dataset_id}.{table.table_id}"
                tbl = client.get_table(table)
                cols = []
                for field in tbl.schema:
                    cols.append(
                        {
                            "column_name": field.name,
                            "data_type": field.field_type,
                            "is_nullable": field.mode != "REQUIRED",
                        }
                    )
                tables_dict[full_name] = cols
        return {"project": self._raw["project"], "tables": tables_dict}

    async def get_tables(self) -> list[str]:
        schema = await self.get_schema()
        return list(schema["tables"].keys())

    async def get_row_count(self, table: str) -> int:
        client = self._get_client()
        query = f"SELECT COUNT(*) AS cnt FROM `{table}`"
        result = list(client.query(query).result())
        return result[0].cnt if result else 0

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        client = self._get_client()
        query = f"SELECT * FROM `{table}` TABLESAMPLE SYSTEM (1 PERCENT) LIMIT {effective_limit}"
        return client.query(query).result().to_dataframe()

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        self._enforce_read_only(query, budget)
        client = self._get_client()
        from google.cloud.bigquery import QueryJobConfig

        job_config = QueryJobConfig()
        job_config.maximum_bytes_billed = 1_000_000_000  # 1GB safety limit
        df = client.query(query, job_config=job_config).result().to_dataframe()
        if len(df) > budget.max_rows:
            raise BudgetExceededError("max_rows", budget.max_rows, len(df))
        return df

    async def get_profiling_metrics(self, table: str) -> dict:
        client = self._get_client()
        total_rows = await self.get_row_count(table)
        tbl_ref = client.get_table(table)
        metrics: dict[str, Any] = {"table": table, "total_rows": total_rows, "columns": {}}
        for field in tbl_ref.schema:
            cname = field.name
            null_query = f"SELECT COUNTIF(`{cname}` IS NULL) AS nulls FROM `{table}`"
            null_result = list(client.query(null_query).result())
            null_count = null_result[0].nulls if null_result else 0
            distinct_query = f"SELECT COUNT(DISTINCT `{cname}`) AS dist FROM `{table}`"
            dist_result = list(client.query(distinct_query).result())
            distinct_count = dist_result[0].dist if dist_result else 0
            col_metrics: dict[str, Any] = {
                "data_type": field.field_type,
                "null_count": null_count,
                "distinct_count": distinct_count,
            }
            if field.field_type in ("INTEGER", "FLOAT", "NUMERIC", "BIGNUMERIC", "FLOAT64", "INT64"):
                stats_query = (
                    f"SELECT AVG(`{cname}`) AS mean_val, STDDEV(`{cname}`) AS stddev_val, "
                    f"MIN(`{cname}`) AS min_val, MAX(`{cname}`) AS max_val FROM `{table}`"
                )
                stats_result = list(client.query(stats_query).result())
                if stats_result:
                    s = stats_result[0]
                    col_metrics.update(
                        {
                            "mean": float(s.mean_val) if s.mean_val else None,
                            "stddev": float(s.stddev_val) if s.stddev_val else None,
                            "min": str(s.min_val) if s.min_val is not None else None,
                            "max": str(s.max_val) if s.max_val is not None else None,
                        }
                    )
            metrics["columns"][cname] = col_metrics
        return metrics

    async def close(self) -> None:
        self._client = None
