async def test_lifecycle_and_event_log(client, create_test_user):
    user, admin = await create_test_user("admin")
    created = await client.post("/api/v1/incidents", headers=admin, json={"title": "Late load", "severity": "high"})
    assert created.status_code == 201, created.text
    incident_id = created.json()["id"]

    for status in ("investigating", "resolved"):
        response = await client.put(f"/api/v1/incidents/{incident_id}", headers=admin, json={"status": status})
        assert response.status_code == 200, response.text
    assert response.json()["resolved_at"]

    events = (await client.get(f"/api/v1/incidents/{incident_id}/events", headers=admin)).json()
    assert len(events) >= 2
    listed = (await client.get("/api/v1/incidents", headers=admin)).json()
    assert listed["items"][0]["id"] == incident_id
