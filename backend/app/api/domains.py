import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.models.anomaly import Anomaly
from app.models.asset import Asset
from app.models.contract import DataContract, SLABreach
from app.models.domain import Domain, DomainAsset
from app.models.metric import MetricDefinition, MetricValue
from app.models.rule import Rule
from app.models.user import User
from app.models.validation import ValidationResult
from app.schemas.common import CursorPage
from app.schemas.domain import (
    DimensionBreakdown,
    DomainAssetSummary,
    DomainCreate,
    DomainDetailResponse,
    DomainHealthResponse,
    DomainResponse,
    DomainUpdate,
    TrendPoint,
)
from app.services.cache import get_or_set
from app.services.rule_engine import DIMENSION_MAP

router = APIRouter()

TREND_DAYS = 30


def _weighted_trust() -> Any:
    """Σ(criticality × trust) / Σ(criticality), on the 0-100 scale. Unscored assets are left out."""
    return (
        func.sum(Asset.criticality * Asset.quality_score)
        / func.nullif(func.sum(Asset.criticality).filter(Asset.quality_score.is_not(None)), 0)
        * 100
    )


def _rounded(value: Any) -> float | None:
    return None if value is None else round(float(value), 2)


@router.get("", response_model=CursorPage[DomainResponse])
async def list_domains(
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("domains", "r"),
) -> Any:
    """Domains with criticality-weighted trust scores."""

    async def build() -> CursorPage[DomainResponse]:
        query = (
            select(
                Domain,
                func.count(DomainAsset.asset_id.distinct()).label("asset_count"),
                _weighted_trust().label("trust_score"),
            )
            .outerjoin(DomainAsset, DomainAsset.domain_id == Domain.id)
            .outerjoin(Asset, Asset.id == DomainAsset.asset_id)
            .where(Domain.org_id == _auth.org_id)
            .group_by(Domain.id)
        )
        query = await apply_cursor(db, query, Domain, Domain.created_at, pagination)
        rows = list((await db.execute(query)).all())
        has_more = len(rows) > pagination["limit"]
        rows = rows[: pagination["limit"]]

        items = []
        for row in rows:
            item = DomainResponse.model_validate(row[0])
            item.asset_count = row.asset_count
            item.trust_score = _rounded(row.trust_score)
            items.append(item)
        return CursorPage(items=items, next_cursor=str(items[-1].id) if has_more else None, has_more=has_more)

    return await get_or_set("dashboard", f"domains:{_auth.org_id}:{pagination['cursor']}:{pagination['limit']}", build)


async def _get_domain(db: AsyncSession, domain_id: uuid.UUID) -> Domain:
    domain = await db.get(Domain, domain_id)
    if not domain or domain.org_id != get_default_org_id():
        raise HTTPException(status_code=404, detail="Domain not found")
    return domain


async def _assets(db: AsyncSession, domain_id: uuid.UUID) -> list[Asset]:
    result = await db.execute(
        select(Asset)
        .join(DomainAsset, DomainAsset.asset_id == Asset.id)
        .where(DomainAsset.domain_id == domain_id)
        .order_by(Asset.criticality.desc(), Asset.name)
    )
    return list(result.scalars().all())


def _domain_trust(assets: list[Asset]) -> float | None:
    scored = [(a.criticality, a.quality_score) for a in assets if a.quality_score is not None]
    weight = sum(criticality for criticality, _ in scored)
    if not weight:
        return None
    return round(sum(criticality * score for criticality, score in scored) / weight * 100, 2)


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


async def _trend(db: AsyncSession, assets: list[Asset]) -> list[TrendPoint]:
    """Daily criticality-weighted score over the last 30 days."""
    if not assets:
        return []
    weights = {a.id: a.criticality for a in assets}
    day = func.date_trunc("day", MetricValue.measured_at)
    result = await db.execute(
        select(MetricValue.asset_id, day.label("day"), func.avg(MetricValue.value).label("score"))
        .join(MetricDefinition, MetricDefinition.id == MetricValue.metric_def_id)
        .where(
            MetricDefinition.name == "trust_score",
            MetricValue.asset_id.in_(weights),
            MetricValue.measured_at >= datetime.now(UTC) - timedelta(days=TREND_DAYS),
        )
        .group_by(MetricValue.asset_id, day)
    )
    totals: dict = {}
    for row in result.all():
        score, weight = totals.get(row.day.date(), (0.0, 0))
        totals[row.day.date()] = (score + row.score * weights[row.asset_id], weight + weights[row.asset_id])
    return [TrendPoint(date=d, trust_score=round(s / w, 2)) for d, (s, w) in sorted(totals.items())]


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


def _to_response(domain: Domain, assets: list[Asset]) -> DomainResponse:
    response = DomainResponse.model_validate(domain)
    response.asset_count = len(assets)
    response.trust_score = _domain_trust(assets)
    return response


@router.get("/{domain_id}", response_model=DomainDetailResponse)
async def get_domain(
    domain_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("domains", "r"),
) -> Any:
    """Domain detail: assets, dimension breakdown and 30-day trend."""
    domain = await _get_domain(db, domain_id)
    assets = await _assets(db, domain_id)
    statuses = await _latest_rule_statuses(db, [a.id for a in assets])

    dimensions = []
    for name, weight in domain.dimension_weights.items():
        results = [s for rule_type, s in statuses if DIMENSION_MAP.get(rule_type) == name and s in ("pass", "fail")]
        passed = results.count("pass")
        dimensions.append(
            DimensionBreakdown(
                name=name,
                weight=weight,
                rules_evaluated=len(results),
                rules_passed=passed,
                score=round(100 * passed / len(results), 2) if results else None,
            )
        )

    return DomainDetailResponse(
        **_to_response(domain, assets).model_dump(),
        dimensions=dimensions,
        assets=[
            DomainAssetSummary(
                id=a.id,
                name=a.name,
                asset_type=a.asset_type,
                criticality=a.criticality,
                trust_score=None if a.quality_score is None else round(a.quality_score * 100, 2),
            )
            for a in assets
        ],
        trend=await _trend(db, assets),
    )


@router.post("", response_model=DomainResponse, status_code=201)
async def create_domain(
    body: DomainCreate,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("domains", "c"),
) -> Any:
    """Create a domain with its own dimension weights."""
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
    return _to_response(domain, await _assets(db, domain.id))


@router.put("/{domain_id}", response_model=DomainResponse)
async def update_domain(
    domain_id: uuid.UUID,
    body: DomainUpdate,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("domains", "u"),
) -> Any:
    """Update a domain's name, owner or weights."""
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
    return _to_response(domain, await _assets(db, domain_id))


async def _slo_compliance(db: AsyncSession, asset_ids: list[uuid.UUID]) -> float | None:
    """Share of the domain's active data contracts with no open breach."""
    if not asset_ids:
        return None
    breached = (
        select(SLABreach.id).where(SLABreach.contract_id == DataContract.id, SLABreach.resolved_at.is_(None)).exists()
    )
    row = (
        await db.execute(
            select(func.count(DataContract.id), func.count(DataContract.id).filter(~breached)).where(
                DataContract.asset_id.in_(asset_ids), DataContract.is_active.is_(True)
            )
        )
    ).one()
    total, compliant = row
    return round(100 * compliant / total, 2) if total else None


@router.get("/{domain_id}/health", response_model=DomainHealthResponse)
async def get_domain_health(
    domain_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("domains", "r"),
) -> Any:
    """Asset count, passing rules, open anomalies and SLO compliance."""
    domain = await _get_domain(db, domain_id)
    assets = await _assets(db, domain_id)
    asset_ids = [a.id for a in assets]
    statuses = await _latest_rule_statuses(db, asset_ids)

    active_anomalies = 0
    if asset_ids:
        result = await db.execute(
            select(func.count()).select_from(Anomaly).where(Anomaly.asset_id.in_(asset_ids), Anomaly.status == "open")
        )
        active_anomalies = result.scalar() or 0

    scored = [a.quality_score for a in assets if a.quality_score is not None]
    return DomainHealthResponse(
        domain_id=domain.id,
        domain_name=domain.name,
        asset_count=len(assets),
        passing_rules=sum(1 for _, status in statuses if status == "pass"),
        total_rules=len(statuses),
        active_anomalies=active_anomalies,
        avg_trust_score=_rounded(sum(scored) / len(scored) * 100) if scored else None,
        trust_score=_domain_trust(assets),
        slo_compliance_pct=await _slo_compliance(db, asset_ids),
    )
