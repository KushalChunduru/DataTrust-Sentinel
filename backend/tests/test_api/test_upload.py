import io

import pandas as pd
import pytest


@pytest.mark.parametrize("name,sep,kind", [("a.csv", ",", "text/csv"), ("a.tsv", "\t", "text/tab-separated-values")])
async def test_upload_infers_the_schema(client, admin, name, sep, kind):
    content = pd.DataFrame({"id": [1, 2], "name": ["x", None]}).to_csv(index=False, sep=sep)
    response = await client.post("/api/v1/upload/csv", headers=admin, files={"file": (name, content, kind)})
    assert response.status_code == 200, response.text
    assert [c["name"] for c in response.json()["columns"]] == ["id", "name"]


async def test_upload_parquet(client, admin):
    pytest.importorskip("pyarrow")
    buffer = io.BytesIO()
    pd.DataFrame({"id": [1]}).to_parquet(buffer)
    response = await client.post(
        "/api/v1/upload/csv",
        headers=admin,
        files={"file": ("a.parquet", buffer.getvalue(), "application/octet-stream")},
    )
    assert response.status_code == 200, response.text


async def test_upload_rejects_other_types_and_disguised_files(client, admin):
    script = await client.post("/api/v1/upload/csv", headers=admin, files={"file": ("a.exe", b"MZ", "text/csv")})
    assert script.status_code == 400
    binary = await client.post(
        "/api/v1/upload/csv", headers=admin, files={"file": ("a.csv", b"MZ\x00\x00\x01", "text/csv")}
    )
    assert binary.status_code == 415
