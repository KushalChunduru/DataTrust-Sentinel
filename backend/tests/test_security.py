"""Security checks that need neither a database nor Redis."""

import json
import logging
import uuid
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from app.auth import PERMISSION_MATRIX, ROLE_HIERARCHY, create_refresh_token, get_current_user
from app.logging_config import JSONFormatter
from app.main import app
from app.schemas.user import UserCreate
from app.services.upload_checks import check_upload

PUBLIC = {
    "/api/v1/health",
    "/api/v1/health/ready",
    "/api/v1/users/register",
    "/api/v1/users/login",
    "/api/v1/users/refresh",
}


def _depends_on_current_user(dependant) -> bool:
    return any(d.call is get_current_user or _depends_on_current_user(d) for d in dependant.dependencies)


def test_every_non_public_route_requires_a_user():
    paths = app.openapi()["paths"]
    unprotected = [
        f"{method.upper()} {path}"
        for path, operations in paths.items()
        for method, operation in operations.items()
        if path not in PUBLIC and not operation.get("security")
    ]
    assert len(paths) > 30
    assert unprotected == []


def test_matrix_covers_every_resource_and_role():
    assert len(PERMISSION_MATRIX) == 14
    assert all(set(roles) == set(ROLE_HIERARCHY) for roles in PERMISSION_MATRIX.values())


def test_security_headers_are_set_on_errors_too():
    response = TestClient(app).get("/api/v1/sources", headers={"X-Request-ID": "trace-1"})
    assert response.status_code == 401
    assert response.headers["X-Request-ID"] == "trace-1"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"


def test_unsafe_request_id_is_replaced():
    response = TestClient(app).get("/api/v1/health", headers={"X-Request-ID": "x" * 200})
    assert response.headers["X-Request-ID"] != "x" * 200


def test_strings_are_trimmed_but_passwords_are_not():
    user = UserCreate(email="  a@example.test ", display_name=" A ", password="  spaced secret  ")
    assert (user.email, user.display_name, user.password) == ("a@example.test", "A", "  spaced secret  ")
    with pytest.raises(ValidationError):
        UserCreate(email="a@example.test", display_name="A", password="x" * 73)


def test_upload_content_must_match_the_extension():
    assert check_upload(".csv", "text/csv", b"a,b\n1,2\n") is None
    assert check_upload(".csv", "image/png", b"a,b\n") is not None
    assert check_upload(".csv", "text/csv", b"\x89PNG\x00") is not None
    assert check_upload(".parquet", "application/octet-stream", b"not parquet") is not None


def test_logs_redact_secrets():
    record = logging.makeLogRecord({"msg": "login password=hunter2 Authorization: Bearer abc.def", "api_key": "k1"})
    line = JSONFormatter().format(record)
    assert "hunter2" not in line and "abc.def" not in line and "k1" not in line
    assert {"timestamp", "level", "logger", "message", "correlation_id", "user_id", "duration_ms"} <= set(
        json.loads(line)
    )


def test_websocket_rejects_a_refresh_token():
    token, _ = create_refresh_token(uuid.uuid4(), uuid.uuid4())
    with pytest.raises(WebSocketDisconnect):  # noqa: SIM117
        with TestClient(app).websocket_connect(f"/api/v1/ws/events?token={token}") as ws:
            ws.receive_json()


def test_migrations_form_a_single_chain():
    script = ScriptDirectory(str(Path(__file__).parents[1] / "alembic"))
    assert len(script.get_heads()) == 1
    assert len(list(script.walk_revisions())) == len(list(Path(script.versions).glob("*.py")))
