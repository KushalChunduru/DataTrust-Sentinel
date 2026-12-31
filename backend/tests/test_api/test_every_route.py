"""Every documented route answers sensibly: 401 without a token, and never a server error."""

import uuid

from app.main import app

PUBLIC = {
    "/api/v1/health",
    "/api/v1/health/ready",
    "/api/v1/users/register",
    "/api/v1/users/login",
    "/api/v1/users/refresh",
}


def _routes():
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            url = path
            for parameter in operation.get("parameters", []):
                if parameter["in"] == "path":
                    url = url.replace(f"{{{parameter['name']}}}", str(uuid.uuid4()))
            yield method.upper(), path, url, operation


async def test_protected_routes_refuse_anonymous_callers(client):
    for method, path, url, _ in _routes():
        if path in PUBLIC:
            continue
        response = await client.request(method, url)
        assert response.status_code == 401, f"{method} {path}: {response.status_code}"


async def test_no_route_fails_with_a_server_error(client, admin, viewer):
    failures = []
    for method, path, url, operation in _routes():
        if path.endswith("/logout"):
            continue
        # Required query parameters, filled with ids that do not exist.
        query = {
            p["name"]: str(uuid.uuid4())
            for p in operation.get("parameters", [])
            if p["in"] == "query" and p.get("required")
        }
        for headers in (admin, viewer):
            body = {} if method in ("POST", "PUT", "PATCH") else None
            response = await client.request(method, url, headers=headers, params=query, json=body)
            if response.status_code >= 500 and path != "/api/v1/health/ready":
                failures.append(f"{method} {path} -> {response.status_code} {response.text[:200]}")
    assert failures == []


async def test_reads_of_seeded_style_data_succeed(client, admin, create_test_asset):
    await create_test_asset(columns={"id": "integer"}, quality_score=0.8)
    for method, path, url, operation in _routes():
        required = [p for p in operation.get("parameters", []) if p.get("required")]
        if method != "GET" or required:
            continue
        response = await client.get(url, headers=admin)
        assert response.status_code == 200, f"{path}: {response.status_code} {response.text[:200]}"
