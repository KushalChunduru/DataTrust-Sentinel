import uuid


async def test_crud_pagination_and_secret_redaction(client, admin):
    ids = []
    for i in range(3):
        created = await client.post(
            "/api/v1/sources",
            headers=admin,
            json={
                "name": f"warehouse-{i}",
                "source_type": "postgresql",
                "connection_params": {"host": "db", "password": "hunter2"},
            },
        )
        assert created.status_code == 201, created.text
        assert "hunter2" not in created.text
        ids.append(created.json()["id"])

    first = (await client.get("/api/v1/sources", headers=admin, params={"limit": 2})).json()
    second = (
        await client.get("/api/v1/sources", headers=admin, params={"limit": 2, "cursor": first["next_cursor"]})
    ).json()
    assert sorted(i["id"] for i in first["items"] + second["items"]) == sorted(ids)

    updated = await client.put(f"/api/v1/sources/{ids[0]}", headers=admin, json={"description": "primary"})
    assert updated.json()["description"] == "primary"
    assert (await client.delete(f"/api/v1/sources/{ids[0]}", headers=admin)).status_code == 204
    assert (await client.get(f"/api/v1/sources/{ids[0]}", headers=admin)).status_code == 404


async def test_validation_errors(client, admin):
    assert (await client.post("/api/v1/sources", headers=admin, json={"name": "x"})).status_code == 422
    assert (await client.get(f"/api/v1/sources/{uuid.uuid4()}", headers=admin)).status_code == 404


async def test_a_source_with_assets_cannot_be_deleted(client, admin, create_test_asset):
    asset = await create_test_asset(columns={"id": "integer"})
    assert (await client.delete(f"/api/v1/sources/{asset.source_id}", headers=admin)).status_code == 409
    assert (await client.get(f"/api/v1/assets/{asset.id}", headers=admin)).status_code == 200
