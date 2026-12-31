import uuid


async def test_runs_are_listed_and_failures_recorded(client, admin, create_test_asset):
    asset = await create_test_asset()
    started = await client.post(
        "/api/v1/profiling/runs", headers=admin, params={"asset_id": str(asset.id), "mode": "incremental"}
    )
    assert started.status_code == 202, started.text
    runs = (await client.get("/api/v1/profiling/runs", headers=admin, params={"asset_id": str(asset.id)})).json()
    assert runs[0]["id"] == started.json()["id"]
    assert runs[0]["status"] in ("completed", "failed")

    assert (
        await client.post("/api/v1/profiling/runs", headers=admin, params={"asset_id": str(uuid.uuid4())})
    ).status_code == 404
    assert (await client.get(f"/api/v1/jobs/{uuid.uuid4()}/status", headers=admin)).status_code == 404
    missing = await client.get(
        "/api/v1/profiling/compare", headers=admin, params={"run_a": str(uuid.uuid4()), "run_b": str(uuid.uuid4())}
    )
    assert missing.status_code == 404
