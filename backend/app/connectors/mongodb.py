"""MongoDB connector."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .base import BaseConnector, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class MongoDBConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._client = None

    async def _get_client(self):
        if self._client is None:
            from motor.motor_asyncio import AsyncIOMotorClient

            self._client = AsyncIOMotorClient(self._raw.get("uri", "mongodb://localhost:27017"))
        return self._client

    def _db(self):
        return self._raw.get("database", "test")

    async def test_connection(self) -> bool:
        client = await self._get_client()
        result = await client[self._db()].command("ping")
        return bool(result.get("ok") == 1.0)

    async def get_schema(self) -> dict:
        client = await self._get_client()
        db = client[self._db()]
        collections = await db.list_collection_names()
        tables: dict[str, list] = {}
        for coll_name in collections:
            sample = await db[coll_name].find_one()
            if sample:
                cols = []
                for i, (key, value) in enumerate(sample.items()):
                    cols.append(
                        {
                            "column_name": key,
                            "data_type": type(value).__name__,
                            "is_nullable": True,
                            "ordinal_position": i,
                        }
                    )
                tables[coll_name] = cols
            else:
                tables[coll_name] = []
        return {"database": self._db(), "tables": tables}

    async def get_tables(self) -> list[str]:
        client = await self._get_client()
        return list(await client[self._db()].list_collection_names())

    async def get_row_count(self, table: str) -> int:
        client = await self._get_client()
        return int(await client[self._db()][table].estimated_document_count())

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)
        client = await self._get_client()
        cursor = client[self._db()][table].aggregate(
            [
                {"$sample": {"size": effective_limit}},
            ]
        )
        docs = await cursor.to_list(length=effective_limit)
        if not docs:
            return pd.DataFrame()
        for doc in docs:
            doc.pop("_id", None)
        return pd.DataFrame(docs)

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        raise NotImplementedError(
            "MongoDB does not support SQL queries. Use get_sample() or the MongoDB aggregation pipeline directly."
        )

    async def get_profiling_metrics(self, table: str) -> dict:
        client = await self._get_client()
        db = client[self._db()]
        total_rows = await db[table].estimated_document_count()

        # Sample documents to infer fields
        sample = await db[table].find_one()
        metrics: dict[str, Any] = {"table": table, "total_rows": total_rows, "columns": {}}
        if not sample:
            return metrics

        for field_name in sample:
            if field_name == "_id":
                continue
            pipeline = [
                {
                    "$group": {
                        "_id": None,
                        "null_count": {"$sum": {"$cond": [{"$eq": [f"${field_name}", None]}, 1, 0]}},
                        "distinct_values": {"$addToSet": f"${field_name}"},
                    }
                },
                {
                    "$project": {
                        "null_count": 1,
                        "distinct_count": {"$size": "$distinct_values"},
                    }
                },
            ]
            try:
                result = await db[table].aggregate(pipeline).to_list(1)
                if result:
                    metrics["columns"][field_name] = {
                        "data_type": type(sample[field_name]).__name__,
                        "null_count": result[0].get("null_count", 0),
                        "distinct_count": result[0].get("distinct_count", 0),
                    }
            except Exception as e:
                logger.warning("Failed to profile %s.%s: %s", table, field_name, e)
                metrics["columns"][field_name] = {
                    "data_type": type(sample[field_name]).__name__,
                    "null_count": 0,
                    "distinct_count": 0,
                }
        return metrics

    async def close(self) -> None:
        if self._client:
            self._client.close()
            self._client = None
