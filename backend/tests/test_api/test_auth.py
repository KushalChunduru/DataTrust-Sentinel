"""Login, token validation, refresh and role enforcement."""

import pytest

from app.auth import PERMISSION_MATRIX


async def test_login_refresh_and_logout(client, create_test_user):
    user, _ = await create_test_user("analyst", password="correct horse battery")
    wrong = await client.post("/api/v1/users/login", json={"email": user.email, "password": "nope-nope"})
    assert wrong.status_code == 401

    tokens = (
        await client.post("/api/v1/users/login", json={"email": user.email, "password": "correct horse battery"})
    ).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert (await client.get("/api/v1/users/me", headers=headers)).json()["role"] == "analyst"

    refreshed = await client.post("/api/v1/users/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    reused = await client.post("/api/v1/users/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401

    assert (
        await client.post("/api/v1/users/logout", headers=headers, json={"refresh_token": tokens["refresh_token"]})
    ).status_code < 300
    assert (await client.get("/api/v1/users/me", headers=headers)).status_code == 401


@pytest.mark.parametrize("token", ["", "garbage", "Bearer"])
async def test_bad_tokens_are_refused(client, token):
    response = await client.get("/api/v1/sources", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")


READABLE = {
    "sources": "/api/v1/sources",
    "assets": "/api/v1/assets",
    "rules": "/api/v1/rules",
    "anomalies": "/api/v1/anomalies",
    "incidents": "/api/v1/incidents",
    "users": "/api/v1/users",
    "alert_channels": "/api/v1/alerts/channels",
    "classification": "/api/v1/classification/labels",
    "lineage": "/api/v1/lineage/graph",
    "audit": "/api/v1/audit",
    "domains": "/api/v1/domains",
}


@pytest.mark.parametrize("role", ["admin", "steward", "engineer", "analyst", "viewer"])
async def test_read_access_follows_the_permission_matrix(client, create_test_user, role):
    _, headers = await create_test_user(role)
    for resource, path in READABLE.items():
        expected = 200 if "r" in PERMISSION_MATRIX[resource][role] else 403
        response = await client.get(path, headers=headers)
        assert response.status_code == expected, f"{role} {path}: {response.status_code} {response.text}"


async def test_viewer_cannot_write(client, viewer):
    for method, path in [
        ("post", "/api/v1/domains"),
        ("post", "/api/v1/rules"),
        ("post", "/api/v1/sources"),
        ("post", "/api/v1/classification/scan"),
        ("post", "/api/v1/lineage/events"),
    ]:
        response = await getattr(client, method)(path, headers=viewer, json={})
        assert response.status_code in (403, 422), f"{path}: {response.status_code}"


async def test_validation_errors_do_not_echo_the_password(client):
    response = await client.post(
        "/api/v1/users/register", json={"email": "a@b.co", "display_name": "x", "password": "s3cret!"}
    )
    assert response.status_code == 422
    assert "s3cret!" not in response.text
