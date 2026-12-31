"""YAML configuration schema for connector definitions."""

from __future__ import annotations

import os
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

TEMPLATE_YAML = """\
# DataTrust Sentinel — connections.yaml
# Configure your data source connections below.
# Passwords: use password_env to reference environment variables (never store plaintext).

connections:
  - name: "prod-postgres"
    type: postgresql
    host: localhost
    port: 5432
    database: mydb
    username: reader
    password_env: PG_PASSWORD
    ssl: true
    options:
      schema: public

  - name: "warehouse"
    type: snowflake
    account: xy12345.us-east-1
    warehouse: COMPUTE_WH
    database: ANALYTICS
    role: READER
    password_env: SF_PASSWORD

  - name: "datalake"
    type: s3
    bucket: my-datalake
    prefix: "raw/"
    format: parquet
    aws_profile: default

  - name: "local-csv"
    type: csv
    path: "./data/"
    options:
      delimiter: ","
      encoding: "utf-8"
"""


class PostgreSQLConfig(BaseModel):
    name: str
    type: Literal["postgresql"]
    host: str = "localhost"
    port: int = 5432
    database: str
    username: str = "postgres"
    password_env: str | None = None
    ssl: bool = False
    options: dict[str, Any] = Field(default_factory=dict)

    @property
    def password(self) -> str | None:
        if self.password_env:
            return os.environ.get(self.password_env)
        return None


class MySQLConfig(BaseModel):
    name: str
    type: Literal["mysql"]
    host: str = "localhost"
    port: int = 3306
    database: str
    username: str = "root"
    password_env: str | None = None
    ssl: bool = False
    options: dict[str, Any] = Field(default_factory=dict)

    @property
    def password(self) -> str | None:
        if self.password_env:
            return os.environ.get(self.password_env)
        return None


class SnowflakeConfig(BaseModel):
    name: str
    type: Literal["snowflake"]
    account: str
    warehouse: str
    database: str
    role: str = "PUBLIC"
    username: str | None = None
    password_env: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)

    @property
    def password(self) -> str | None:
        if self.password_env:
            return os.environ.get(self.password_env)
        return None


class BigQueryConfig(BaseModel):
    name: str
    type: Literal["bigquery"]
    project: str
    dataset: str | None = None
    credentials_path: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class MongoDBConfig(BaseModel):
    name: str
    type: Literal["mongodb"]
    uri: str = "mongodb://localhost:27017"
    database: str
    options: dict[str, Any] = Field(default_factory=dict)


class S3Config(BaseModel):
    name: str
    type: Literal["s3"]
    bucket: str
    prefix: str = ""
    format: str = "parquet"
    aws_profile: str | None = None
    endpoint_url: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class SQLiteConfig(BaseModel):
    name: str
    type: Literal["sqlite"]
    path: str
    options: dict[str, Any] = Field(default_factory=dict)


class MSSQLConfig(BaseModel):
    name: str
    type: Literal["mssql"]
    host: str = "localhost"
    port: int = 1433
    database: str
    username: str = "sa"
    password_env: str | None = None
    driver: str = "ODBC Driver 18 for SQL Server"
    options: dict[str, Any] = Field(default_factory=dict)

    @property
    def password(self) -> str | None:
        if self.password_env:
            return os.environ.get(self.password_env)
        return None


class CSVConfig(BaseModel):
    name: str
    type: Literal["csv"]
    path: str
    options: dict[str, Any] = Field(default_factory=dict)


class KafkaConfig(BaseModel):
    name: str
    type: Literal["kafka"]
    bootstrap_servers: str = "localhost:9092"
    topic: str | None = None
    group_id: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


ConnectionConfigUnion = (
    PostgreSQLConfig
    | MySQLConfig
    | SnowflakeConfig
    | BigQueryConfig
    | MongoDBConfig
    | S3Config
    | SQLiteConfig
    | MSSQLConfig
    | CSVConfig
    | KafkaConfig
)

CONFIG_TYPE_MAP: dict[str, type[BaseModel]] = {
    "postgresql": PostgreSQLConfig,
    "mysql": MySQLConfig,
    "snowflake": SnowflakeConfig,
    "bigquery": BigQueryConfig,
    "mongodb": MongoDBConfig,
    "s3": S3Config,
    "sqlite": SQLiteConfig,
    "mssql": MSSQLConfig,
    "csv": CSVConfig,
    "kafka": KafkaConfig,
}


class ConnectionsFile(BaseModel):
    """Top-level connections.yaml schema."""

    connections: list[dict[str, Any]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_connections(self) -> ConnectionsFile:
        seen_names: set[str] = set()
        for conn in self.connections:
            name = conn.get("name")
            if not name:
                raise ValueError("Each connection must have a 'name'")
            if name in seen_names:
                raise ValueError(f"Duplicate connection name: {name}")
            seen_names.add(name)
            conn_type = conn.get("type")
            if conn_type not in CONFIG_TYPE_MAP:
                raise ValueError(
                    f"Unknown connection type '{conn_type}' for '{name}'. "
                    f"Supported: {', '.join(CONFIG_TYPE_MAP.keys())}"
                )
        return self

    def get_typed_configs(self) -> list[BaseModel]:
        configs = []
        for conn in self.connections:
            conn_type = conn["type"]
            model_cls = CONFIG_TYPE_MAP[conn_type]
            configs.append(model_cls(**conn))
        return configs


def generate_template() -> str:
    return TEMPLATE_YAML
