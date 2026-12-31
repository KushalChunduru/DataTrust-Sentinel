import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.models.anomaly import Anomaly
from app.models.asset import Asset
from app.models.domain import Domain, DomainAsset
from app.models.rule import Rule
from app.models.validation import ValidationResult
from app.schemas.common import CursorPage
from app.schemas.domain import (
    DimensionBreakdown,
    DomainCreate,
    DomainDetailResponse,
    DomainHealthResponse,
    DomainResponse,
    DomainUpdate,
)

router = APIRouter()

RULE_DIMENSIONS = {
    "not_null": "completeness",
    "unique": "uniqueness",
    "range": "validity",
    "pattern": "validity",
    "cardinality": "validity",
    "freshness": "timeliness",
    "referential": "consistency",
    "schema": "consistency",
    "distribution": "accuracy",
    "custom_sql": "accuracy",
}


@router.get("", response_model=CursorPage[DomainResponse])
async def list_domains(
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    org_id = _auth.org_id

    query = (
        select(
            Domain,
            func.count(DomainAsset.asset_id.distinct()).label("asset_count"),
            func.avg(Asset.quality_score).label("trust_score"),
        )
        .outerjoin(DomainAsset, DomainAsset.domain_id == Domain.id)
        .outerjoin(Asset, Asset.id == DomainAsset.asset_id)
        .where(Domain.org_id == org_id)
        .group_by(Domain.id)
    )

    query = await apply_cursor(db, query, Domain, Domain.created_at, pagination)
    result = await db.execute(query)
    rows = list(result.all())

    has_more = len(rows) > pagination["limit"]
    if has_more:
        rows = rows[: pagination["limit"]]

    items = []
    for row in rows:
        d = row[0]
        items.append(DomainResponse(
            id=d.id,
            org_id=d.org_id,
            name=d.name,
            owner=d.owner,
            description=d.description,
            dimension_weights=d.dimension_weights,
            created_at=d.created_at,
            updated_at=d.updated_at,
            trust_score=round(float(row.trust_score), 2) if row.trust_score is not None else None,
            asset_count=row.asset_count,
        ))

    return CursorPage(
        items=items,
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


async def _get_domain(db: AsyncSession, domain_id: uuid.UUID) -> Domain:
    domain = await db.get(Domain, domain_id)
    if not domain or domain.org_id != get_default_org_id():
        raise HTTPException(status_code=404, detail="Domain not found")
    return domain


async def _asset_ids(db: AsyncSession, domain_id: uuid.UUID) -> list[uuid.UUID]:
    result = await db.execute(select(DomainAsset.asset_id).where(DomainAsset.domain_id == domain_id))
    return list(result.scalars().all())


async def _average_score(db: AsyncSession, asset_ids: list[uuid.UUID]) -> float | None:
    if not asset_ids:
        return None
    result = await db.execute(select(func.avg(Asset.quality_score)).where(Asset.id.in_(asset_ids)))
    score = result.scalar()
    return round(float(score), 2) if score is not None else None


async def _latest_rule_statuses(db: AsyncSession, asset_ids: list[uuid.UUID]) -> list[tuple[str, str | None]]:
    """(rule_type, latest validation status) for every enabled rule on the assets."""
    if not asset_ids:
        return []
    latest = (
        select(ValidationResult.rule_id, ValidationResult.status)
        .distinct(ValidationResult.rule_id)
        .order_by(ValidationResult.rule_id, ValidationResult.created_at.desc())
        .subquery()
    )
    result = await db.execute(
        select(Rule.rule_type, latest.c.status)
        .outerjoin(latest, latest.c.rule_id == Rule.id)
        .where(Rule.asset_id.in_(asset_ids), Rule.enabled.is_(True))
    )
    return [(row.rule_type, row.status) for row in result.all()]


async def _set_assets(db: AsyncSession, domain_id: uuid.UUID, asset_ids: list[uuid.UUID]) -> None:
    wanted = set(asset_ids)
    if wanted:
        found = await db.execute(select(func.count()).select_from(Asset).where(Asset.id.in_(wanted)))
        if found.scalar() != len(wanted):
            raise HTTPException(status_code=422, detail="One or more assets do not exist")
    await db.execute(delete(DomainAsset).where(DomainAsset.domain_id == domain_id))
    db.add_all([DomainAsset(domain_id=domain_id, asset_id=asset_id) for asset_id in wanted])
    await db.flush()


async def _ensure_name_free(db: AsyncSession, name: str, domain_id: uuid.UUID | None = None) -> None:
    query = select(Domain.id).where(Domain.org_id == get_default_org_id(), Domain.name == name)
    if domain_id:
        query = query.where(Domain.id != domain_id)
    if (await db.execute(query)).first():
        raise HTTPException(status_code=409, detail="A domain with this name already exists")


async def _to_response(db: AsyncSession, domain: Domain) -> DomainResponse:
    asset_ids = await _asset_ids(db, domain.id)
    response = DomainResponse.model_validate(domain)
    response.asset_count = len(asset_ids)
    response.trust_score = await _average_score(db, asset_ids)
    return response


@router.get("/{domain_id}", response_model=DomainDetailResponse)
async def get_domain(
    domain_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    domain = await _get_domain(db, domain_id)
    base = await _to_response(db, domain)
    statuses = await _latest_rule_statuses(db, await _asset_ids(db, domain_id))

    dimensions = []
    for name, weight in domain.dimension_weights.items():
        results = [s for rule_type, s in statuses if RULE_DIMENSIONS.get(rule_type) == name and s]
        passed = results.count("passed")
        dimensions.append(DimensionBreakdown(
            name=name,
            weight=weight,
            rules_evaluated=len(results),
            rules_passed=passed,
            score=round(100 * passed / len(results), 2) if results else None,
        ))

    return DomainDetailResponse(**base.model_dump(), dimensions=dimensions)


@router.post("", response_model=DomainResponse, status_code=201)
async def create_domain(
    body: DomainCreate,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("rules", "c"),
):
    await _ensure_name_free(db, body.name)
    domain = Domain(
        org_id=get_default_org_id(),
        name=body.name,
        owner=body.owner,
        description=body.description,
        dimension_weights=body.dimension_weights.model_dump(),
    )
    db.add(domain)
    await db.flush()
    await _set_assets(db, domain.id, body.asset_ids)
    await db.refresh(domain)
    return await _to_response(db, domain)


@router.put("/{domain_id}", response_model=DomainResponse)
async def update_domain(
    domain_id: uuid.UUID,
    body: DomainUpdate,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("rules", "u"),
):
    domain = await _get_domain(db, domain_id)

    # Null means "leave unchanged" except for description, which may be cleared.
    changes = body.model_dump(exclude_unset=True, exclude={"asset_ids"})
    changes = {k: v for k, v in changes.items() if v is not None or k == "description"}
    if "name" in changes:
        await _ensure_name_free(db, changes["name"], domain_id)
    for field, value in changes.items():
        setattr(domain, field, value)

    await db.flush()
    if body.asset_ids is not None:
        await _set_assets(db, domain_id, body.asset_ids)
    await db.refresh(domain)
    return await _to_response(db, domain)


@router.get("/{domain_id}/health", response_model=DomainHealthResponse)
async def get_domain_health(
    domain_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    domain = await _get_domain(db, domain_id)
    asset_ids = await _asset_ids(db, domain_id)
    statuses = await _latest_rule_statuses(db, asset_ids)

    active_anomalies = 0
    if asset_ids:
        result = await db.execute(
            select(func.count()).select_from(Anomaly)
            .where(Anomaly.asset_id.in_(asset_ids), Anomaly.status == "open")
        )
        active_anomalies = result.scalar() or 0

    return DomainHealthResponse(
        domain_id=domain.id,
        domain_name=domain.name,
        asset_count=len(asset_ids),
        passing_rules=sum(1 for _, status in statuses if status == "passed"),
        total_rules=len(statuses),
        active_anomalies=active_anomalies,
        avg_trust_score=await _average_score(db, asset_ids),
    )
