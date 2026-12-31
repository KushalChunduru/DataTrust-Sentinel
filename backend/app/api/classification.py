import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.database import async_session_factory
from app.models.asset import Asset, Column
from app.models.classification import Classification, SensitivityLabel
from app.models.job import Job
from app.models.source import Source
from app.schemas.classification import (
    ClassificationLabelOverride,
    ClassificationResponse,
    ClassificationScanRequest,
    ClassificationScanResponse,
    ComplianceMapping,
    SensitivityLabelWithCount,
)
from app.schemas.common import CursorPage
from app.services.classifier import DATA_TYPES, classify_column, detect_from_name

router = APIRouter()
logger = logging.getLogger(__name__)

STEWARD_ENGINE = "steward_override"

DEFAULT_LABELS = {
    "Public": None,
    "Internal": "GDPR",
    "Confidential": "GDPR,DPDP Act 2023",
    "Restricted": "GDPR,DPDP Act 2023,HIPAA,PCI DSS",
}

CATEGORY_REGULATIONS = {
    "Restricted": ["GDPR", "DPDP Act 2023"],
    "Confidential": ["GDPR", "DPDP Act 2023"],
    "Internal": ["GDPR"],
    "Public": [],
}

SAMPLE_ROWS = 1000


def _detected_type(engine: str, column_name: str) -> str | None:
    _, sep, data_type = engine.partition(":")
    return data_type if sep else detect_from_name(column_name)


@router.get("/scans", response_model=CursorPage[ClassificationResponse])
async def list_classification_scans(
    asset_id: uuid.UUID | None = None,
    category: str | None = None,
    min_confidence: float | None = None,
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    query = (
        select(
            Classification,
            Asset.name.label("asset_name"),
            Column.name.label("column_name"),
            SensitivityLabel.name.label("label_name"),
            SensitivityLabel.category.label("label_category"),
        )
        .join(Asset, Classification.asset_id == Asset.id)
        .join(Column, Classification.column_id == Column.id)
        .join(SensitivityLabel, Classification.label_id == SensitivityLabel.id)
    )

    if asset_id:
        query = query.where(Classification.asset_id == asset_id)
    if category:
        query = query.where(SensitivityLabel.category == category)
    if min_confidence is not None:
        query = query.where(Classification.confidence >= min_confidence)

    query = await apply_cursor(db, query, Classification, Classification.created_at, pagination)
    result = await db.execute(query)
    rows = list(result.all())

    has_more = len(rows) > pagination["limit"]
    if has_more:
        rows = rows[: pagination["limit"]]

    items = []
    for row in rows:
        cls = row[0]
        items.append(ClassificationResponse(
            id=cls.id,
            asset_id=cls.asset_id,
            column_id=cls.column_id,
            job_id=cls.job_id,
            label_id=cls.label_id,
            confidence=cls.confidence,
            engine=cls.engine,
            created_at=cls.created_at,
            asset_name=row.asset_name,
            column_name=row.column_name,
            label_name=row.label_name,
            label_category=row.label_category,
            detected_type=_detected_type(cls.engine, row.column_name),
            sensitivity_label=row.label_name,
        ))

    return CursorPage(
        items=items,
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


async def _ensure_labels(db: AsyncSession) -> dict[str, SensitivityLabel]:
    org_id = get_default_org_id()
    result = await db.execute(select(SensitivityLabel).where(SensitivityLabel.org_id == org_id))
    labels = {label.category: label for label in result.scalars().all()}
    for category, regulation in DEFAULT_LABELS.items():
        if category not in labels:
            labels[category] = SensitivityLabel(
                org_id=org_id, name=category, category=category, regulation=regulation
            )
            db.add(labels[category])
    await db.flush()
    return labels


async def _load_samples(db: AsyncSession, asset: Asset) -> dict[str, list]:
    """Sample values for file-backed sources. Other sources are classified on column names only."""
    source = await db.get(Source, asset.source_id)
    path = (source.connection_params or {}).get("path") if source else None
    if not path or not Path(path).is_file():
        return {}

    suffix = Path(path).suffix.lower()
    if suffix == ".parquet":
        frame = pd.read_parquet(path).head(SAMPLE_ROWS)
    elif suffix in (".csv", ".tsv"):
        sep = "\t" if suffix == ".tsv" else ","
        frame = pd.read_csv(path, sep=sep, nrows=SAMPLE_ROWS, dtype=str)
    else:
        return {}
    return {str(name): frame[name].dropna().tolist() for name in frame.columns}


async def _classify_asset(db: AsyncSession, asset: Asset, job_id: uuid.UUID) -> int:
    labels = await _ensure_labels(db)
    samples = await _load_samples(db, asset)

    columns = (await db.execute(select(Column).where(Column.asset_id == asset.id))).scalars().all()
    overridden = set((await db.execute(
        select(Classification.column_id).where(
            Classification.asset_id == asset.id, Classification.engine == STEWARD_ENGINE
        )
    )).scalars().all())

    # A rescan replaces earlier machine results and leaves steward decisions alone.
    await db.execute(delete(Classification).where(
        Classification.asset_id == asset.id, Classification.engine != STEWARD_ENGINE
    ))

    found = 0
    for col in columns:
        if col.id in overridden:
            continue
        detection = classify_column(col.name, samples.get(col.name))
        if not detection:
            col.sensitivity_label = None
            continue
        label = labels[detection.category]
        db.add(Classification(
            asset_id=asset.id,
            column_id=col.id,
            job_id=job_id,
            label_id=label.id,
            confidence=detection.confidence,
            engine=detection.engine,
        ))
        col.sensitivity_label = label.name
        found += 1
    return found


async def _run_classification_scan(asset_id: uuid.UUID, job_id: uuid.UUID) -> None:
    # Runs after the request has finished, so it needs its own session.
    async with async_session_factory() as db:
        job = await db.get(Job, job_id)
        try:
            asset = await db.get(Asset, asset_id)
            found = await _classify_asset(db, asset, job_id)
            job.status = "completed"
            job.progress_percent = 100
            job.result = {"asset_id": str(asset_id), "columns_classified": found}
            job.completed_at = datetime.now(timezone.utc)
            await db.commit()
        except Exception as exc:
            logger.exception("Classification scan failed for asset %s", asset_id)
            await db.rollback()
            job = await db.get(Job, job_id)
            job.status = "failed"
            job.error_message = str(exc)[:500]
            job.completed_at = datetime.now(timezone.utc)
            await db.commit()


@router.post("/scan", response_model=ClassificationScanResponse, status_code=202)
async def trigger_classification_scan(
    body: ClassificationScanRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("sources", "c"),
):
    asset = await db.get(Asset, body.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    job = Job(
        org_id=get_default_org_id(),
        job_type="classification_scan",
        status="queued",
        result={"asset_id": str(body.asset_id)},
    )
    db.add(job)
    await db.commit()

    background_tasks.add_task(_run_classification_scan, body.asset_id, job.id)

    return ClassificationScanResponse(job_id=job.id)


@router.get("/labels", response_model=list[SensitivityLabelWithCount])
async def list_sensitivity_labels(
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    org_id = get_default_org_id()
    query = (
        select(
            SensitivityLabel,
            func.count(Classification.id).label("column_count"),
        )
        .outerjoin(Classification, Classification.label_id == SensitivityLabel.id)
        .where(SensitivityLabel.org_id == org_id)
        .group_by(SensitivityLabel.id)
        .order_by(SensitivityLabel.name)
    )
    result = await db.execute(query)
    rows = list(result.all())

    return [
        SensitivityLabelWithCount(
            id=row[0].id,
            org_id=row[0].org_id,
            name=row[0].name,
            category=row[0].category,
            regulation=row[0].regulation,
            created_at=row[0].created_at,
            column_count=row.column_count,
        )
        for row in rows
    ]


@router.get("/compliance", response_model=list[ComplianceMapping])
async def get_compliance_mappings(
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    query = (
        select(
            Classification,
            Column.name.label("column_name"),
            Asset.name.label("asset_name"),
            SensitivityLabel.category.label("label_category"),
            SensitivityLabel.name.label("label_name"),
        )
        .join(Column, Classification.column_id == Column.id)
        .join(Asset, Classification.asset_id == Asset.id)
        .join(SensitivityLabel, Classification.label_id == SensitivityLabel.id)
        .order_by(SensitivityLabel.category.desc(), Classification.confidence.desc())
    )
    result = await db.execute(query)
    rows = list(result.all())

    mappings = []
    for row in rows:
        cls = row[0]
        category = row.label_category

        data_type = _detected_type(cls.engine, row.column_name)
        if data_type in DATA_TYPES:
            regulations = DATA_TYPES[data_type][1]
        else:
            regulations = CATEGORY_REGULATIONS.get(category, [])

        mappings.append(ComplianceMapping(
            column_id=cls.column_id,
            column_name=row.column_name,
            asset_name=row.asset_name,
            data_type_detected=data_type or "unknown",
            sensitivity_category=category,
            regulations=sorted(regulations),
            confidence=cls.confidence,
        ))

    return mappings


@router.post("/labels/{column_id}", response_model=ClassificationResponse)
@router.put("/labels/{column_id}", response_model=ClassificationResponse, include_in_schema=False)
async def override_classification_label(
    column_id: uuid.UUID,
    body: ClassificationLabelOverride,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "u"),
):
    column = await db.get(Column, column_id)
    if not column:
        raise HTTPException(status_code=404, detail="Column not found")

    label = await db.get(SensitivityLabel, body.label_id)
    if not label or label.org_id != get_default_org_id():
        raise HTTPException(status_code=404, detail="Sensitivity label not found")

    result = await db.execute(
        select(Classification)
        .where(Classification.column_id == column_id)
        .order_by(Classification.created_at.desc())
    )
    classification = result.scalars().first()

    if not classification:
        # The scan missed this column, so the steward's label is the first result.
        job = Job(org_id=get_default_org_id(), job_type="classification_override", status="completed")
        db.add(job)
        await db.flush()
        classification = Classification(
            asset_id=column.asset_id, column_id=column_id, job_id=job.id, confidence=1.0
        )
        db.add(classification)
    elif body.confidence is None:
        classification.confidence = 1.0

    classification.label_id = label.id
    if body.confidence is not None:
        classification.confidence = body.confidence
    classification.engine = STEWARD_ENGINE
    column.sensitivity_label = label.name

    await db.flush()
    await db.refresh(classification)

    return ClassificationResponse(
        id=classification.id,
        asset_id=classification.asset_id,
        column_id=classification.column_id,
        job_id=classification.job_id,
        label_id=classification.label_id,
        confidence=classification.confidence,
        engine=classification.engine,
        created_at=classification.created_at,
        column_name=column.name,
        label_name=label.name,
        label_category=label.category,
        detected_type=detect_from_name(column.name),
        sensitivity_label=label.name,
    )
