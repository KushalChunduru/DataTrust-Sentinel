"""Full lifecycle: upload a CSV, profile, validate, detect, score, then change the schema."""

import pandas as pd

CSV_HEADER = "order_id,email,amount,status\n"


def _csv(rows: int, bad: int = 0) -> str:
    lines = []
    for i in range(rows):
        email = "" if i < bad else f"user{i}@example.com"
        lines.append(f"{i},{email},{100 + i % 17},{'paid' if i % 3 else 'open'}")
    return CSV_HEADER + "\n".join(lines) + "\n"


async def _upload(client, admin, content: str, name: str = "orders.csv"):
    response = await client.post("/api/v1/upload/csv", headers=admin, files={"file": (name, content, "text/csv")})
    assert response.status_code == 200, response.text
    return response.json()


async def test_upload_profile_validate_score_and_schema_change(client, admin, db):
    uploaded = await _upload(client, admin, _csv(200, bad=20))
    asset_id = uploaded["asset_id"]
    assert uploaded["row_count"] == 200

    created = await client.post(
        "/api/v1/rules",
        headers=admin,
        json={
            "name": "email required",
            "rule_type": "not_null",
            "severity": "critical",
            "asset_id": asset_id,
            "parameters": {"column": "email"},
        },
    )
    assert created.status_code == 201, created.text

    run = await client.post("/api/v1/profiling/runs", headers=admin, params={"asset_id": asset_id})
    assert run.status_code in (200, 201, 202), run.text
    job = run.json()

    status = (await client.get(f"/api/v1/jobs/{job['id']}/status", headers=admin)).json()
    assert status["status"] == "completed", status
    assert status["progress_pct"] == 100

    latest = (await client.get(f"/api/v1/assets/{asset_id}/profile/latest", headers=admin)).json()
    email = next(c for c in latest["profile"]["columns"] if c["column_name"] == "email")
    assert round(email["null_pct"]) == 10
    assert "user5@example.com" not in str(latest), "raw values must not be stored"

    results = (await client.get(f"/api/v1/rules/{created.json()['id']}/results", headers=admin)).json()
    assert results[0]["status"] == "fail"

    trust = (await client.get(f"/api/v1/trust-scores/{asset_id}", headers=admin)).json()
    assert 0 < trust["overall_score"] < 100
    assert len(trust["dimensions"]) == 6
    history = (await client.get(f"/api/v1/trust-scores/{asset_id}/history", headers=admin)).json()
    assert history["history"]

    # The file behind the source changes shape: a column disappears.
    source = (await client.get(f"/api/v1/sources/{uploaded['source_id']}", headers=admin)).json()
    path = source["connection_params"]["path"]
    pd.read_csv(path).drop(columns=["status"]).to_csv(path, index=False)

    again = await client.post("/api/v1/profiling/runs", headers=admin, params={"asset_id": asset_id})
    status = (await client.get(f"/api/v1/jobs/{again.json()['id']}/status", headers=admin)).json()
    assert status["status"] == "completed", status

    from sqlalchemy import text

    changes = (await db.execute(text("SELECT change_type, column_name FROM schema_change_event"))).all()
    assert ("removal", "status") in [tuple(c) for c in changes]

    compare = await client.get(
        "/api/v1/profiling/compare", headers=admin, params={"run_a": job["id"], "run_b": again.json()["id"]}
    )
    assert compare.status_code == 200, compare.text


async def test_anomaly_is_detected_after_a_row_count_collapse(client, admin):
    uploaded = await _upload(client, admin, _csv(500), "events.csv")
    asset_id = uploaded["asset_id"]
    source = (await client.get(f"/api/v1/sources/{uploaded['source_id']}", headers=admin)).json()
    path = source["connection_params"]["path"]

    for i in range(12):
        pd.read_csv(path).head(500 - i % 3).to_csv(path, index=False)
        await client.post("/api/v1/profiling/runs", headers=admin, params={"asset_id": asset_id})
    pd.read_csv(path).head(40).to_csv(path, index=False)
    await client.post("/api/v1/profiling/runs", headers=admin, params={"asset_id": asset_id})

    anomalies = (await client.get("/api/v1/anomalies", headers=admin, params={"asset_id": asset_id})).json()
    assert any(a["metric_name"] == "row_count" for a in anomalies["items"]), anomalies

    target = anomalies["items"][0]
    ack = await client.patch(
        f"/api/v1/anomalies/{target['id']}/acknowledge", headers=admin, json={"label": "TP", "comment": "load failed"}
    )
    assert ack.status_code == 200, ack.text
    performance = (await client.get("/api/v1/ml/performance", headers=admin)).json()
    assert performance["true_positives"] == 1


async def test_shifted_values_are_stored_as_drift(client, admin, db):
    from sqlalchemy import text

    uploaded = await _upload(client, admin, _csv(400), "payments.csv")
    asset_id = uploaded["asset_id"]
    source = (await client.get(f"/api/v1/sources/{uploaded['source_id']}", headers=admin)).json()
    path = source["connection_params"]["path"]
    await client.post("/api/v1/profiling/runs", headers=admin, params={"asset_id": asset_id})
    frame = pd.read_csv(path)
    frame.assign(amount=frame["amount"] + 500).to_csv(path, index=False)
    await client.post("/api/v1/profiling/runs", headers=admin, params={"asset_id": asset_id})

    stored = await db.execute(
        text(
            "SELECT max(v.value) FROM metric_value v JOIN metric_definition d ON d.id = v.metric_def_id "
            "WHERE d.name = 'drift_psi' AND v.asset_id = :asset"
        ),
        {"asset": asset_id},
    )
    assert stored.scalar_one() > 0.25
    drift = (await client.get(f"/api/v1/assets/{asset_id}/drift", headers=admin)).json()
    assert "amount" in str(drift)
