import uuid


def _event(kind: str, inputs: list[str], outputs: list[str]) -> dict:
    return {
        "eventType": kind,
        "eventTime": "2026-01-01T02:00:00Z",
        "run": {"runId": str(uuid.uuid4())},
        "job": {"namespace": "airflow", "name": "nightly"},
        "inputs": [{"namespace": "wh", "name": n} for n in inputs],
        "outputs": [{"namespace": "wh", "name": n} for n in outputs],
    }


async def test_openlineage_graph_impact_and_delete(client, admin, create_test_asset):
    a, b, c = [await create_test_asset(name=n, fully_qualified_name=f"wh.{n}", quality_score=0.8) for n in "abc"]

    for kind in ("START", "COMPLETE"):
        first = await client.post("/api/v1/lineage/events", headers=admin, json=_event(kind, ["a"], ["b"]))
        assert first.status_code == 201, first.text
    assert first.json()["updated_edges"] == 1
    second = await client.post("/api/v1/lineage/events", headers=admin, json=_event("COMPLETE", ["b", "zz"], ["c"]))
    assert second.json()["unresolved_datasets"] == ["wh.zz"]

    graph = (await client.get("/api/v1/lineage/graph", headers=admin)).json()
    assert len(graph["nodes"]) == 3 and len(graph["edges"]) == 2
    assert graph["nodes"][0]["trust_score"] == 80.0
    assert graph["edges"][0]["job_name"] == "nightly"

    impact = (await client.get(f"/api/v1/lineage/impact/{a.id}", headers=admin)).json()
    assert {(n["name"], n["hop_distance"]) for n in impact} == {("b", 1), ("c", 2)}
    upstream = (await client.get(f"/api/v1/lineage/upstream/{c.id}", headers=admin)).json()
    assert {n["name"] for n in upstream} == {"a", "b"}

    edges = (await client.get("/api/v1/lineage/edges", headers=admin, params={"source_asset_id": str(a.id)})).json()
    assert (await client.delete(f"/api/v1/lineage/edges/{edges['items'][0]['id']}", headers=admin)).status_code == 204
    assert len((await client.get("/api/v1/lineage/graph", headers=admin)).json()["edges"]) == 1
