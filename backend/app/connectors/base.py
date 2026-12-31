"""Abstract base connector with QueryBudget enforcement."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field


class QueryBudget(BaseModel):
    """Resource limits for any query a connector executes."""

    max_rows: int = Field(default=100_000, ge=0)
    max_seconds: float = Field(default=30.0, gt=0)
    read_only: bool = Field(default=True)


class ConnectionConfig(BaseModel):
    """Base configuration for all connectors."""

    name: str
    type: str
    options: dict[str, Any] = Field(default_factory=dict)


class BudgetExceededError(Exception):
    def __init__(self, limit_name: str, limit_value: Any, actual_value: Any) -> None:
        self.limit_name = limit_name
        self.limit_value = limit_value
        self.actual_value = actual_value
        super().__init__(
            f"Budget exceeded: {limit_name} limit={limit_value}, actual={actual_value}"
        )


class BaseConnector(ABC):
    """Abstract base for all DataTrust Sentinel connectors.

    Every method that touches the data source must respect QueryBudget
    and enforce read_only mode.
    """

    def __init__(self, config: ConnectionConfig) -> None:
        self._config = config

    @property
    def name(self) -> str:
        return self._config.name

    @property
    def connector_type(self) -> str:
        return self._config.type

    @abstractmethod
    async def test_connection(self) -> bool:
        """Verify source is reachable and credentials are valid."""
        ...

    @abstractmethod
    async def get_schema(self) -> dict:
        """Return schema metadata (databases, schemas, tables, columns)."""
        ...

    @abstractmethod
    async def get_tables(self) -> list[str]:
        """Return list of table/asset names."""
        ...

    @abstractmethod
    async def get_row_count(self, table: str) -> int:
        """Return approximate row count for a table."""
        ...

    @abstractmethod
    async def get_sample(
        self, table: str, limit: int = 100, budget: QueryBudget | None = None
    ) -> pd.DataFrame:
        """Return a sample of rows from the table."""
        ...

    @abstractmethod
    async def execute_query(
        self, query: str, budget: QueryBudget | None = None
    ) -> pd.DataFrame:
        """Execute a read-only query against the source."""
        ...

    @abstractmethod
    async def get_profiling_metrics(self, table: str) -> dict:
        """Compute profiling metrics for a table.

        Returns dict with per-column stats: null_count, distinct_count,
        min, max, mean, stddev, total_rows.
        """
        ...

    async def close(self) -> None:
        """Clean up connections. Override if needed."""
        pass

    def _enforce_read_only(self, query: str, budget: QueryBudget) -> None:
        if not budget.read_only:
            return
        normalized = query.strip().upper()
        write_keywords = ("INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE")
        for kw in write_keywords:
            if normalized.startswith(kw):
                raise PermissionError(
                    f"Query blocked: {kw} not allowed in read-only mode"
                )
