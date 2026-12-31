"""Sorting with cursor pagination, the job_progress view and recall from injected anomalies."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.models.job import Job
from app.services import metrics_store
from app.services.anomaly_service import injected_recall
from tests.conftest import ORG_ID


async def test_assets_sort_across_pages(client, admin, create_test_asset):
    for name in ("pear", "apple", "mango"):
        await create_test_asset(name=name)
    params = {"sort": "name", "order": "asc", "limit": 2}
    first = (await client.get("/api/v1/assets", headers=admin, params=params)).json()
    rest = (await client.get("/api/v1/assets", headers=admin, params=params | {"cursor": first["next_cursor"]})).json()
    assert [a["name"] for a in first["items"] + rest["items"]] == ["apple", "mango", "pear"]


async def test_job_progress_view_follows_the_job(db):
    job = Job(org_id=ORG_ID, job_type="profile", status="running", progress_percent=40)
    db.add(job)
    await db.commit()
    row = await db.execute(text("SELECT status, progress_pct FROM job_progress WHERE job_id = :i"), {"i": job.id})
    assert row.one() == ("running", 40)


async def test_injected_spikes_are_recalled(db, create_test_asset):
    asset = await create_test_asset()
    now = datetime.now(UTC)
    for day in range(30):
        value = 1000 + (day * 37 % 11)
        await metrics_store.record(db, asset.id, "row_count", value, at=now - timedelta(days=30 - day))
    await db.commit()
    assert (await injected_recall(db, asset.id)) == {"injected": 1, "detected": 1, "recall": 1.0}
    assert (await injected_recall(db, uuid.uuid4()))["recall"] is None
