async def test_crud_templates_export_and_execution(client, admin, create_test_asset):
    asset = await create_test_asset(columns={"email": "text"})
    templates = (await client.get("/api/v1/rules/templates", headers=admin)).json()
    assert len(templates) >= 8

    created = await client.post(
        "/api/v1/rules",
        headers=admin,
        json={
            "name": "email present",
            "rule_type": "not_null",
            "severity": "high",
            "asset_id": str(asset.id),
            "parameters": {"column": "email"},
        },
    )
    assert created.status_code == 201, created.text
    rule_id = created.json()["id"]

    updated = await client.put(
        f"/api/v1/rules/{rule_id}", headers=admin, json={"parameters": {"column": "email", "threshold": 5}}
    )
    assert updated.json()["current_version"] == 2

    suite = (await client.get("/api/v1/rules/export/gx", headers=admin, params={"asset_id": str(asset.id)})).json()
    assert suite["expectations"][0]["expectation_type"] == "expect_column_values_to_not_be_null"

    executed = await client.post(f"/api/v1/rules/{rule_id}/execute", headers=admin)
    assert executed.status_code == 200, executed.text
    assert executed.json()["status"] == "error"  # never profiled, so there is nothing to check

    assert (await client.delete(f"/api/v1/rules/{rule_id}", headers=admin)).status_code == 204
    assert (await client.get(f"/api/v1/rules/{rule_id}", headers=admin)).status_code == 404
