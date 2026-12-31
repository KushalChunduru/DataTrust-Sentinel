import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.connectors.base import QueryBudget
from app.database import async_session_factory
from app.logging_config import redact_text
from app.models.asset import Asset, Column
from app.models.classification import Classification, SensitivityLabel
from app.models.job import Job
from app.models.user import User
from app.schemas.classification import (
    ClassificationLabelOverride,
    ClassificationResponse,
    ClassificationScanRequest,
    ClassificationScanResponse,
    ComplianceMapping,
    SensitivityLabelWithCount,
)
from app.schemas.common import CursorPage
from app.services.cache import get_or_set
from app.services.classifier import (
    DATA_TYPES,
    HANDLING_REQUIREMENTS,
    VALUE_PATTERNS,
    classify_column,
    detect_from_name,
)
from app.services.data_access import PostgresSource, get_live_source, recent_snapshots
from app.services.event_bus import EventType, emit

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
    _auth: User = require_permission("classification", "r"),
) -> Any:
    """Classification results per column."""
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
        items.append(
            ClassificationResponse(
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
            )
        )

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
            labels[category] = SensitivityLabel(org_id=org_id, name=category, category=category, regulation=regulation)
            db.add(labels[category])
    await db.flush()
    return labels


async def _match_ratios(db: AsyncSession, asset: Asset, columns: list[Column]) -> dict[uuid.UUID, dict[str, float]]:
    """Share of each column's values matching each PII pattern.

    The counting runs where the data lives (in the source database, or over the
    uploaded file); only the counts reach the classifier.
    """
    live = await get_live_source(db, asset)
    if live is None:
        return {}
    budget = QueryBudget(max_rows=10, max_seconds=30, read_only=True)
    ratios: dict[uuid.UUID, dict[str, float]] = {}
    try:
        for column in columns:
            found = {}
            for data_type, pattern in VALUE_PATTERNS.items():
                try:
                    total, matched = await live.pattern_counts(column.name, pattern, budget)
                except Exception:
                    logger.warning("Pattern check could not run for column %s", column.name)
                    break
                if total and matched:
                    found[data_type] = matched / total
            ratios[column.id] = found
    finally:
        if isinstance(live, PostgresSource):
            await live.close()
    return ratios


async def _classify_asset(db: AsyncSession, asset: Asset, job_id: uuid.UUID) -> int:
    labels = await _ensure_labels(db)
    columns = list((await db.execute(select(Column).where(Column.asset_id == asset.id))).scalars().all())
    ratios = await _match_ratios(db, asset, columns)
    snapshots = await recent_snapshots(db, asset.id, 1)
    profile = snapshots[0].columns_json if snapshots else {}
    stats = {}
    if isinstance(profile.get("columns"), list):
        stats = {c["column_name"]: c for c in profile["columns"]}

    overridden = set(
        (
            await db.execute(
                select(Classification.column_id).where(
                    Classification.asset_id == asset.id, Classification.engine == STEWARD_ENGINE
                )
            )
        )
        .scalars()
        .all()
    )

    # A rescan replaces earlier machine results and leaves steward decisions alone.
    await db.execute(
        delete(Classification).where(Classification.asset_id == asset.id, Classification.engine != STEWARD_ENGINE)
    )

    found = 0
    for col in columns:
        if col.id in overridden:
            continue
        detection = classify_column(col.name, col.data_type, stats.get(col.name), ratios.get(col.id))
        if not detection:
            col.sensitivity_label = None
            continue
        label = labels[detection.category]
        db.add(
            Classification(
                asset_id=asset.id,
                column_id=col.id,
                job_id=job_id,
                label_id=label.id,
                confidence=detection.confidence,
                engine=detection.engine,
            )
        )
        col.sensitivity_label = label.name
        found += 1
    return found


async def _run_classification_scan(asset_id: uuid.UUID, job_id: uuid.UUID) -> None:
    # Runs after the request has finished, so it needs its own session.
    async with async_session_factory() as db:
        job = await db.get(Job, job_id)
        if job is None:
            return
        try:
            asset = await db.get(Asset, asset_id)
            if asset is None:
                raise LookupError("Asset no longer exists")
            found = await _classify_asset(db, asset, job_id)
            job.status = "completed"
            job.progress_percent = 100
            job.result = {"asset_id": str(asset_id), "columns_classified": found}
            job.completed_at = datetime.now(UTC)
            emit(db, EventType.CLASSIFICATION_COMPLETE, "asset", asset_id, f"{found} sensitive columns in {asset.name}")
            await db.commit()
        except Exception as exc:
            logger.exception("Classification scan failed for asset %s", asset_id)
            await db.rollback()
            job = await db.get(Job, job_id)
            if job is None:
                return
            job.status = "failed"
            job.error_message = redact_text(str(exc))[:500]
            job.completed_at = datetime.now(UTC)
            emit(db, EventType.JOB_FAILED, "job", job_id, "Classification scan failed")
            await db.commit()


@router.post("/scan", response_model=ClassificationScanResponse, status_code=202)
async def trigger_classification_scan(
    body: ClassificationScanRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("classification", "c"),
) -> Any:
    """Classify an asset's columns from names, statistics and match counts. Raw values are never collected."""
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
    _auth: User = require_permission("classification", "r"),
) -> Any:
    """Sensitivity labels with the number of columns at each level."""

    async def build() -> list[SensitivityLabelWithCount]:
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

    return await get_or_set("classification", "labels", build)


@router.get("/compliance", response_model=list[ComplianceMapping])
async def get_compliance_mappings(
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("classification", "r"),
) -> Any:
    """Classified columns mapped to DPDP, GDPR, HIPAA and PCI DSS with handling requirements."""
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
        regulations = DATA_TYPES[data_type][1] if data_type in DATA_TYPES else CATEGORY_REGULATIONS.get(category, [])

        mappings.append(
            ComplianceMapping(
                column_id=cls.column_id,
                column_name=row.column_name,
                asset_name=row.asset_name,
                data_type_detected=data_type or "unknown",
                sensitivity_category=category,
                regulations=sorted(regulations),
                handling_requirements={r: HANDLING_REQUIREMENTS.get(r, []) for r in sorted(regulations)},
                confidence=cls.confidence,
            )
        )

    return mappings


@router.post("/labels/{column_id}", response_model=ClassificationResponse)
@router.put("/labels/{column_id}", response_model=ClassificationResponse, include_in_schema=False)
async def override_classification_label(
    column_id: uuid.UUID,
    body: ClassificationLabelOverride,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("classification", "u"),
) -> Any:
    """Override or confirm a column's label (steward)."""
    column = await db.get(Column, column_id)
    if not column:
        raise HTTPException(status_code=404, detail="Column not found")

    label = await db.get(SensitivityLabel, body.label_id)
    if not label or label.org_id != get_default_org_id():
        raise HTTPException(status_code=404, detail="Sensitivity label not found")

    result = await db.execute(
        select(Classification).where(Classification.column_id == column_id).order_by(Classification.created_at.desc())
    )
    classification = result.scalars().first()

    if not classification:
        # The scan missed this column, so the steward's label is the first result.
        job = Job(org_id=get_default_org_id(), job_type="classification_override", status="completed")
        db.add(job)
        await db.flush()
        classification = Classification(asset_id=column.asset_id, column_id=column_id, job_id=job.id, confidence=1.0)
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
