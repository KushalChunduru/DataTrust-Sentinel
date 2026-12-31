import uuid


async def test_list_detail_columns_and_criticality(client, admin, create_test_asset):
    asset = await create_test_asset(columns={"id": "integer", "email": "text"}, domain="Finance")
    listed = (await client.get("/api/v1/assets", headers=admin, params={"domain": "Finance"})).json()
    assert [a["id"] for a in listed["items"]] == [str(asset.id)]
    assert listed["items"][0]["criticality"] == 2

    columns = (await client.get(f"/api/v1/assets/{asset.id}/columns", headers=admin)).json()
    assert [c["name"] for c in columns] == ["id", "email"]

    changed = await client.put(f"/api/v1/assets/{asset.id}", headers=admin, json={"criticality": 4})
    assert changed.json()["criticality"] == 4
    assert (await client.put(f"/api/v1/assets/{asset.id}", headers=admin, json={"criticality": 9})).status_code == 422
    listed = (await client.get("/api/v1/assets", headers=admin, params={"domain": "Finance"})).json()
    assert listed["items"][0]["criticality"] == 4, "the cached list must be dropped after a write"


async def test_missing_asset_and_missing_profile(client, admin, create_test_asset):
    asset = await create_test_asset()
    assert (await client.get(f"/api/v1/assets/{uuid.uuid4()}", headers=admin)).status_code == 404
    for kind in ("latest", "baseline"):
        assert (await client.get(f"/api/v1/assets/{asset.id}/profile/{kind}", headers=admin)).status_code == 404
