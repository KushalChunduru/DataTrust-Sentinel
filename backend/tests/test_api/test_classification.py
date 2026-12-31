async def test_upload_scan_labels_override_and_compliance(client, admin):
    rows = "".join(f"{i},person{i}@example.com,123-45-{6000 + i},{i}\n" for i in range(40))
    uploaded = (
        await client.post(
            "/api/v1/upload/csv",
            headers=admin,
            files={"file": ("people.csv", "id,contact,ssn,qty\n" + rows, "text/csv")},
        )
    ).json()

    scan = await client.post("/api/v1/classification/scan", headers=admin, json={"asset_id": uploaded["asset_id"]})
    assert scan.status_code in (200, 201, 202), scan.text

    columns = (await client.get(f"/api/v1/assets/{uploaded['asset_id']}/columns", headers=admin)).json()
    labels = {c["name"]: c["sensitivity_label"] for c in columns}
    assert labels["ssn"] == "Restricted"
    assert labels["contact"] == "Confidential", "found by value pattern, not by name"
    assert labels["qty"] is None

    counted = (await client.get("/api/v1/classification/labels", headers=admin)).json()
    assert {label["name"] for label in counted} == {"Public", "Internal", "Confidential", "Restricted"}

    compliance = (await client.get("/api/v1/classification/compliance", headers=admin)).json()
    ssn = next(c for c in compliance if c["column_name"] == "ssn")
    assert "HIPAA" in ssn["regulations"] and ssn["handling_requirements"]["HIPAA"]
    assert "123-45-" not in str(compliance)

    contact = next(c for c in columns if c["name"] == "contact")
    restricted = next(label for label in counted if label["name"] == "Restricted")
    override = await client.put(
        f"/api/v1/classification/labels/{contact['id']}", headers=admin, json={"label_id": restricted["id"]}
    )
    assert override.status_code == 200, override.text
