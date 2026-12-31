import uuid

from app.services import metrics_store

WEIGHTS = {
    "completeness": 0.25,
    "accuracy": 0.25,
    "consistency": 0.2,
    "timeliness": 0.1,
    "uniqueness": 0.1,
    "validity": 0.1,
}


async def test_score_history_and_domain_aggregation(client, admin, db, create_test_asset):
    critical = await create_test_asset(quality_score=0.9, criticality=4)
    minor = await create_test_asset(quality_score=0.4, criticality=1)
    await metrics_store.record(db, critical.id, "trust_score", 90.0)
    await db.commit()

    history = (await client.get(f"/api/v1/trust-scores/{critical.id}/history", headers=admin)).json()
    assert [p["score"] for p in history["history"]] == [90.0]
    assert (await client.get(f"/api/v1/trust-scores/{uuid.uuid4()}", headers=admin)).status_code == 404

    domain = await client.post(
        "/api/v1/domains",
        headers=admin,
        json={
            "name": "Finance",
            "owner": "A",
            "dimension_weights": WEIGHTS,
            "asset_ids": [str(critical.id), str(minor.id)],
        },
    )
    assert domain.status_code == 201, domain.text
    assert domain.json()["trust_score"] == 80.0  # (4*90 + 1*40) / 5

    detail = (await client.get(f"/api/v1/domains/{domain.json()['id']}", headers=admin)).json()
    assert detail["asset_count"] == 2
    assert detail["trend"][-1]["trust_score"] == 90.0
    health = (await client.get(f"/api/v1/domains/{domain.json()['id']}/health", headers=admin)).json()
    assert health["trust_score"] == 80.0 and health["slo_compliance_pct"] is None

    listed = (await client.get("/api/v1/domains", headers=admin)).json()
    assert listed["items"][0]["trust_score"] == 80.0
    duplicate = await client.post(
        "/api/v1/domains", headers=admin, json={"name": "Finance", "owner": "B", "dimension_weights": WEIGHTS}
    )
    assert duplicate.status_code == 409
    renamed = await client.put(f"/api/v1/domains/{domain.json()['id']}", headers=admin, json={"owner": "C"})
    assert renamed.json()["owner"] == "C"


async def test_an_unprofiled_asset_keeps_its_recorded_score(client, admin, create_test_asset):
    asset = await create_test_asset(quality_score=0.6)
    trust = (await client.get(f"/api/v1/trust-scores/{asset.id}", headers=admin)).json()
    assert trust["overall_score"] == 60.0 and trust["health_status"] == "critical"
