"""Alert channels, webhooks, contracts, reports, monitors."""

import uuid

from app.services.data_contracts import check_all_contracts


async def test_alert_channel_secrets_survive_a_round_trip(client, admin, db):
    from app.models.alert import AlertChannel

    created = await client.post(
        "/api/v1/alerts/channels",
        headers=admin,
        json={
            "name": "ops",
            "channel_type": "slack",
            "configuration": {"webhook_url": "https://hooks.example/abc"},
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["configuration"]["webhook_url"] == "***"
    channel_id = created.json()["id"]
    updated = await client.put(
        f"/api/v1/alerts/channels/{channel_id}",
        headers=admin,
        json={"configuration": created.json()["configuration"], "severity_filter": ["critical"]},
    )
    assert updated.status_code == 200, updated.text
    stored = await db.get(AlertChannel, uuid.UUID(channel_id))
    assert stored.configuration["webhook_url"] == "https://hooks.example/abc"
    assert stored.configuration["severity_filter"] == ["critical"]


async def test_webhook_rejects_metadata_addresses(client, admin):
    body = {"name": "n", "event_types": ["anomaly.detected"], "url": "http://169.254.169.254/latest"}
    assert (await client.post("/api/v1/webhooks", headers=admin, json=body)).status_code == 422


async def test_contract_breach_raises_one_incident(client, admin, db, create_test_asset):
    asset = await create_test_asset(criticality=4)
    created = await client.post(
        "/api/v1/contracts",
        headers=admin,
        json={
            "name": "orders SLA",
            "asset_id": str(asset.id),
            "owner": "data team",
            "sla_freshness_hours": 24,
        },
    )
    assert created.status_code == 201, created.text

    assert await check_all_contracts(db) == 1
    assert await check_all_contracts(db, only_due=False) == 0, "an open breach is not reported twice"

    compliance = (await client.get(f"/api/v1/contracts/{created.json()['id']}/compliance", headers=admin)).json()
    assert compliance["overall_compliant"] is False
    assert len(compliance["history"]) == 2
    assert compliance["error_budget_pct"] == 0
    listed = (await client.get("/api/v1/contracts", headers=admin)).json()
    assert listed["items"][0]["compliant"] is False
    incidents = (await client.get("/api/v1/incidents", headers=admin)).json()
    assert incidents["items"][0]["severity"] == "critical"
    breaches = await client.get(f"/api/v1/contracts/{created.json()['id']}/breaches", headers=admin)
    assert breaches.status_code == 200


async def test_report_is_generated_and_downloaded(client, admin, create_test_asset):
    asset = await create_test_asset(name="<script>alert(1)</script>")
    queued = await client.post(
        "/api/v1/reports/generate",
        headers=admin,
        json={"asset_id": str(asset.id), "format": "html", "report_type": "trust_score"},
    )
    assert queued.status_code == 202, queued.text
    downloaded = await client.get(queued.json()["download_url"], headers=admin)
    assert downloaded.status_code == 200, downloaded.text
    assert "<script>alert(1)" not in downloaded.text
    preview = await client.get(f"/api/v1/reports/preview/{asset.id}", headers=admin, params={"format": "json"})
    assert preview.json()["asset_name"] == asset.name
    assert (await client.get(f"/api/v1/reports/{uuid.uuid4()}/download", headers=admin)).status_code == 404


async def test_monitor_trigger_runs_the_pipeline(client, admin, create_test_asset):
    asset = await create_test_asset()
    bad = {"name": "n", "job_type": "profile", "asset_id": str(asset.id), "cron_expression": "not a cron"}
    assert (await client.post("/api/v1/scheduler/jobs", headers=admin, json=bad)).status_code == 422
    created = await client.post("/api/v1/scheduler/jobs", headers=admin, json=bad | {"cron_expression": "0 2 * * *"})
    assert created.status_code == 201, created.text
    triggered = await client.post(f"/api/v1/scheduler/jobs/{created.json()['id']}/trigger", headers=admin)
    assert triggered.status_code == 202, triggered.text
    status = await client.get(f"/api/v1/jobs/{triggered.json()['run_id']}/status", headers=admin)
    assert status.json()["status"] in ("completed", "failed")


async def test_channels_webhooks_and_monitors_with_history_can_be_deleted(client, admin, db, create_test_asset):
    from app.models.alert import AlertDelivery
    from app.models.webhook import WebhookDelivery

    channel = (
        await client.post(
            "/api/v1/alerts/channels",
            headers=admin,
            json={
                "name": "c",
                "channel_type": "email",
                "configuration": {"recipients": ["a@example.com"]},
            },
        )
    ).json()
    webhook = (
        await client.post(
            "/api/v1/webhooks",
            headers=admin,
            json={
                "name": "w",
                "event_types": ["anomaly.detected"],
                "url": "https://example.com/hook",
                "secret": "0123456789abcdef",
            },
        )
    ).json()
    assert "id" in channel and "id" in webhook, (channel, webhook)
    db.add(AlertDelivery(channel_id=uuid.UUID(channel["id"]), status="sent", attempts=1))
    db.add(WebhookDelivery(webhook_id=uuid.UUID(webhook["id"]), event_type="anomaly.detected"))
    await db.commit()

    assert "id" in channel and "id" in webhook, (channel, webhook)
    for path in (f"/api/v1/alerts/channels/{channel['id']}", f"/api/v1/webhooks/{webhook['id']}"):
        response = await client.delete(path, headers=admin)
        assert response.status_code == 204, response.text
