"""Load and validate connections.yaml configuration."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import yaml

from .base import BaseConnector
from .config_schema import CONFIG_TYPE_MAP, ConnectionsFile
from .registry import get_connector

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATHS = [
    "connections.yaml",
    "connections.yml",
    ".datatrust/connections.yaml",
]


def find_config_file(search_paths: list[str] | None = None) -> Path | None:
    paths = search_paths or DEFAULT_CONFIG_PATHS
    for p in paths:
        path = Path(p)
        if path.is_file():
            return path
    return None


def load_config(path: str | Path) -> ConnectionsFile:
    """Load and validate a connections.yaml file."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(path) as f:
        raw = yaml.safe_load(f)
    if raw is None:
        raw = {"connections": []}
    return ConnectionsFile(**raw)


def resolve_passwords(connections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Resolve password_env references to actual environment variable values."""
    resolved = []
    for conn in connections:
        conn_copy = dict(conn)
        password_env = conn_copy.get("password_env")
        if password_env:
            value = os.environ.get(password_env)
            if value is None:
                logger.warning(
                    "Environment variable %s not set for connection %s",
                    password_env,
                    conn.get("name", "unknown"),
                )
            conn_copy["_resolved_password"] = value
        resolved.append(conn_copy)
    return resolved


def load_connectors(path: str | Path) -> list[BaseConnector]:
    """Load config, validate, and instantiate all connectors."""
    config = load_config(path)
    typed_configs = config.get_typed_configs()
    resolved = resolve_passwords(config.connections)

    connectors = []
    for conn_dict in resolved:
        try:
            connector = get_connector(conn_dict)
            connectors.append(connector)
            logger.info("Loaded connector: %s (%s)", conn_dict["name"], conn_dict["type"])
        except Exception as e:
            logger.error(
                "Failed to load connector %s: %s", conn_dict.get("name", "unknown"), e
            )
    return connectors


def validate_config(path: str | Path) -> list[str]:
    """Validate a config file and return a list of errors (empty if valid)."""
    errors = []
    try:
        config = load_config(path)
        for conn in config.connections:
            conn_type = conn.get("type")
            if conn_type not in CONFIG_TYPE_MAP:
                errors.append(f"Unknown type '{conn_type}' for '{conn.get('name')}'")
            else:
                try:
                    model_cls = CONFIG_TYPE_MAP[conn_type]
                    model_cls(**conn)
                except Exception as e:
                    errors.append(f"Invalid config for '{conn.get('name')}': {e}")
    except Exception as e:
        errors.append(str(e))
    return errors
