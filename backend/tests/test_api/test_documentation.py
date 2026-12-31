"""The published API description is complete, and its request examples are accepted by the models."""

import importlib
import pkgutil

from pydantic import BaseModel

import app.schemas
from app.main import app as api


def test_every_operation_is_described():
    paths = api.openapi()["paths"]
    missing = [f"{m} {p}" for p, ops in paths.items() for m, op in ops.items() if not op.get("description")]
    assert missing == []


def test_request_examples_validate():
    checked = 0
    for module in pkgutil.iter_modules(app.schemas.__path__):
        for value in vars(importlib.import_module(f"app.schemas.{module.name}")).values():
            if isinstance(value, type) and issubclass(value, BaseModel):
                for example in (value.model_config.get("json_schema_extra") or {}).get("examples", []):
                    value.model_validate(example)
                    checked += 1
    assert checked >= 8
