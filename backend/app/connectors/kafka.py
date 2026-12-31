"""Kafka topic sampling connector."""

from __future__ import annotations

import json
import logging
from typing import Any

import pandas as pd

from .base import BaseConnector, ConnectionConfig, QueryBudget

logger = logging.getLogger(__name__)


class KafkaConnector(BaseConnector):
    def __init__(self, config: ConnectionConfig, raw_config: dict[str, Any]) -> None:
        super().__init__(config)
        self._raw = raw_config
        self._consumer: Any = None

    async def _get_consumer(self):
        if self._consumer is None:
            from aiokafka import AIOKafkaConsumer

            self._consumer = AIOKafkaConsumer(
                bootstrap_servers=self._raw.get("bootstrap_servers", "localhost:9092"),
                group_id=self._raw.get("group_id"),
                auto_offset_reset="earliest",
                enable_auto_commit=False,
                value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            )
            await self._consumer.start()
        return self._consumer

    async def test_connection(self) -> bool:
        consumer = await self._get_consumer()
        topics = await consumer.topics()
        return len(topics) > 0

    async def get_schema(self) -> dict:
        consumer = await self._get_consumer()
        topics = await consumer.topics()
        return {"bootstrap_servers": self._raw.get("bootstrap_servers"), "tables": {t: [] for t in topics}}

    async def get_tables(self) -> list[str]:
        consumer = await self._get_consumer()
        topics = await consumer.topics()
        return list(topics)

    async def get_row_count(self, table: str) -> int:
        consumer = await self._get_consumer()
        partitions = consumer.partitions_for_topic(table) or set()
        from aiokafka import TopicPartition

        tps = [TopicPartition(table, p) for p in partitions]
        end_offsets = await consumer.end_offsets(tps)
        beginning_offsets = await consumer.beginning_offsets(tps)
        total = 0
        for tp in tps:
            total += end_offsets.get(tp, 0) - beginning_offsets.get(tp, 0)
        return total

    async def get_sample(self, table: str, limit: int = 100, budget: QueryBudget | None = None) -> pd.DataFrame:
        budget = budget or QueryBudget()
        effective_limit = min(limit, budget.max_rows)

        from aiokafka import AIOKafkaConsumer

        consumer = AIOKafkaConsumer(
            table,
            bootstrap_servers=self._raw.get("bootstrap_servers", "localhost:9092"),
            auto_offset_reset="earliest",
            enable_auto_commit=False,
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            consumer_timeout_ms=int(budget.max_seconds * 1000),
        )
        await consumer.start()
        try:
            messages = []
            async for msg in consumer:
                messages.append(msg.value)
                if len(messages) >= effective_limit:
                    break
        finally:
            await consumer.stop()
        return pd.DataFrame(messages) if messages else pd.DataFrame()

    async def execute_query(self, query: str, budget: QueryBudget | None = None) -> pd.DataFrame:
        raise NotImplementedError("Kafka connector does not support SQL queries. Use get_sample() to consume messages.")

    async def get_profiling_metrics(self, table: str) -> dict:
        df = await self.get_sample(table, limit=1000)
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

    async def close(self) -> None:
        if self._consumer:
            await self._consumer.stop()
            self._consumer = None
