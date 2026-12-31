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


def test_every_body_has_an_example_its_model_accepts():
    models = {}
    for package in (app.schemas,):
        for module in pkgutil.iter_modules(package.__path__):
            for name, value in vars(importlib.import_module(f"app.schemas.{module.name}")).items():
                if isinstance(value, type) and issubclass(value, BaseModel):
                    models[name] = value
    missing, rejected = [], []
    for path, operations in api.openapi()["paths"].items():
        for method, operation in operations.items():
            body = operation.get("requestBody", {}).get("content", {}).get("application/json")
            success = [r for c, r in operation["responses"].items() if c.startswith("2")]
            answers = [r["content"]["application/json"] for r in success if "application/json" in r.get("content", {})]
            missing += [f"{method} {path}" for part in [body, *answers] if part and part.get("example") is None]
            name = body and body["schema"].get("$ref", "").rsplit("/", 1)[-1]
            if name in models:
                try:
                    models[name].model_validate(body["example"])
                except ValueError as error:
                    rejected.append(f"{method} {path}: {error}")
    assert missing == []
    assert rejected == []
