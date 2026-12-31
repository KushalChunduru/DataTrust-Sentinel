import uuid

from app.models.anomaly import Anomaly
from app.models.lineage import LineageEdge
from app.models.ml import ModelVersion
from app.models.schema_change import SchemaChangeEvent


async def test_list_detail_feedback_and_retuning(client, admin, db, create_test_asset):
    from sqlalchemy import select

    asset = await create_test_asset()
    anomalies = [
        Anomaly(
            org_id=uuid.UUID(int=1),
            asset_id=asset.id,
            metric_name="row_count",
            severity="high",
            status="open",
            expected_value=10,
            actual_value=1,
            deviation_sigma=4,
            description="drop",
        )
        for _ in range(50)
    ]
    db.add_all(anomalies)
    await db.commit()

    listed = (await client.get("/api/v1/anomalies", headers=admin, params={"limit": 10})).json()
    assert len(listed["items"]) == 10 and listed["has_more"]
    assert (await client.get(f"/api/v1/anomalies/{anomalies[0].id}", headers=admin)).status_code == 200
    assert (await client.get(f"/api/v1/anomalies/{uuid.uuid4()}", headers=admin)).status_code == 404

    for anomaly in anomalies:  # all false positives, so the model should be retuned at the fiftieth
        response = await client.patch(
            f"/api/v1/anomalies/{anomaly.id}/acknowledge", headers=admin, json={"label": "FP"}
        )
        assert response.status_code == 200, response.text

    versions = (await db.execute(select(ModelVersion))).scalars().all()
    assert len(versions) == 1
    assert versions[0].hyperparameters["contamination"] != 0.1
    performance = (await client.get("/api/v1/anomalies/ml/performance", headers=admin)).json()
    assert performance["false_positives"] == 50 and performance["per_asset"][0]["precision"] == 0


async def test_detail_shows_upstream_schema_changes(client, db, admin, create_test_asset):
    upstream = await create_test_asset(name="raw", columns={"id": "integer"})
    asset = await create_test_asset(name="mart", columns={"id": "integer"})
    db.add(LineageEdge(source_asset_id=upstream.id, target_asset_id=asset.id, edge_type="etl"))
    db.add(
        SchemaChangeEvent(
            asset_id=upstream.id, change_type="removal", column_name="amount", severity="breaking", schema_hash="x"
        )
    )
    anomaly = Anomaly(
        org_id=uuid.UUID(int=1),
        asset_id=asset.id,
        metric_name="row_count",
        severity="high",
        status="open",
        actual_value=1,
    )
    db.add(anomaly)
    await db.commit()

    detail = (await client.get(f"/api/v1/anomalies/{anomaly.id}", headers=admin)).json()
    assert [c["column_name"] for c in detail["related_schema_changes"]] == ["amount"]
