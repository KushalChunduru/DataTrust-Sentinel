"""Connector registry — auto-discover and instantiate connectors."""

from __future__ import annotations

import logging
from typing import Any

from .base import BaseConnector, ConnectionConfig

logger = logging.getLogger(__name__)

_REGISTRY: dict[str, type[Any]] = {}  # each takes (config, raw_config)


def register_connector(connector_type: str, cls: type[BaseConnector]) -> None:
    _REGISTRY[connector_type] = cls


def get_connector(config: dict[str, Any]) -> BaseConnector:
    """Instantiate a connector from a config dict."""
    conn_type = config.get("type")
    if not conn_type:
        raise ValueError("Connection config must have a 'type' field")
    if conn_type not in _REGISTRY:
        raise ValueError(f"Unknown connector type '{conn_type}'. Registered: {', '.join(_REGISTRY.keys())}")
    cls = _REGISTRY[conn_type]
    base_config = ConnectionConfig(
        name=config.get("name", conn_type),
        type=conn_type,
        options=config.get("options", {}),
    )
    connector: BaseConnector = cls(config=base_config, raw_config=config)
    return connector


def list_registered() -> list[str]:
    return list(_REGISTRY.keys())


def _auto_discover() -> None:
    """Register all built-in connectors."""
    from .bigquery import BigQueryConnector
    from .csv_connector import CSVConnector
    from .kafka import KafkaConnector
    from .mongodb import MongoDBConnector
    from .mssql import MSSQLConnector
    from .mysql import MySQLConnector
    from .postgresql import PostgreSQLConnector
    from .s3_parquet import S3ParquetConnector
    from .snowflake import SnowflakeConnector
    from .sqlite import SQLiteConnector

    register_connector("postgresql", PostgreSQLConnector)
    register_connector("mysql", MySQLConnector)
    register_connector("snowflake", SnowflakeConnector)
    register_connector("bigquery", BigQueryConnector)
    register_connector("mongodb", MongoDBConnector)
    register_connector("s3", S3ParquetConnector)
    register_connector("sqlite", SQLiteConnector)
    register_connector("mssql", MSSQLConnector)
    register_connector("csv", CSVConnector)
    register_connector("kafka", KafkaConnector)


_auto_discover()
