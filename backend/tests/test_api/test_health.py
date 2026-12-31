from app.main import app


async def test_liveness_and_readiness(client):
    assert (await client.get("/api/v1/health")).status_code == 200
    ready = await client.get("/api/v1/health/ready")
    assert ready.status_code in (200, 503)
    assert ready.json()["checks"]["db"] == "ok"


async def test_health_reports_shutting_down(client, monkeypatch):
    monkeypatch.setattr(app.state, "shutting_down", True, raising=False)
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "shutting_down"


async def test_openapi_and_metrics(client):
    spec = (await client.get("/openapi.json")).json()
    assert len(spec["paths"]) > 70
    assert "http_requests" in (await client.get("/metrics")).text
