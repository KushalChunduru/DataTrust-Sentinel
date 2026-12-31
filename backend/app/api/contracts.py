"""Data Contract and SLA management endpoints."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.models.asset import Asset
from app.models.contract import DataContract, SLABreach, SLACheck
from app.models.user import User
from app.schemas.common import CursorPage
from app.schemas.contract import (
    ContractComplianceResponse,
    ContractCreate,
    ContractResponse,
    ContractUpdate,
    SLABreachResponse,
)
from app.services.data_contracts import (
    WINDOW_DAYS,
    budget_consumed_pct,
    compliance_pct,
    evaluate,
)

router = APIRouter()


@router.get("", response_model=CursorPage[ContractResponse])
async def list_contracts(
    asset_id: uuid.UUID | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: dict = Depends(cursor_params),
    _auth: User = require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
) -> Any:
    """List data contracts with their current compliance."""
    query = select(DataContract).where(DataContract.org_id == _auth.org_id)
    if asset_id:
        query = query.where(DataContract.asset_id == asset_id)
    if is_active is not None:
        query = query.where(DataContract.is_active == is_active)

    query = await apply_cursor(db, query, DataContract, DataContract.created_at, pagination)
    items = list((await db.execute(query)).scalars().all())
    has_more = len(items) > pagination["limit"]
    items = items[: pagination["limit"]]

    latest = {
        row[0]: row[1]
        for row in (
            (
                await db.execute(
                    select(SLACheck.contract_id, SLACheck.compliant)
                    .where(SLACheck.contract_id.in_([c.id for c in items]))
                    .distinct(SLACheck.contract_id)
                    .order_by(SLACheck.contract_id, SLACheck.checked_at.desc())
                )
            ).all()
        )
    }
    responses = [ContractResponse.model_validate(c) for c in items]
    for response in responses:
        response.compliant = latest.get(response.id)

    return CursorPage(
        items=responses,
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("", response_model=ContractResponse, status_code=201)
async def create_contract(
    body: ContractCreate,
    _auth: User = require_permission("rules", "c"),
    db: AsyncSession = Depends(get_session),
) -> Any:
    """Create a data contract with SLA targets for an asset."""
    asset = await db.get(Asset, body.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    contract = DataContract(
        org_id=_auth.org_id,
        **body.model_dump(),
    )
    db.add(contract)
    await db.commit()
    await db.refresh(contract)
    return ContractResponse.model_validate(contract)


@router.get("/{contract_id}", response_model=ContractResponse)
async def get_contract(
    contract_id: uuid.UUID,
    _auth: User = require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
) -> Any:
    """Get one data contract."""
    contract = await db.get(DataContract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    return ContractResponse.model_validate(contract)


@router.put("/{contract_id}", response_model=ContractResponse)
async def update_contract(
    contract_id: uuid.UUID,
    body: ContractUpdate,
    _auth: User = require_permission("rules", "u"),
    db: AsyncSession = Depends(get_session),
) -> Any:
    """Update a data contract."""
    contract = await db.get(DataContract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(contract, key, value)

    await db.commit()
    await db.refresh(contract)
    return ContractResponse.model_validate(contract)


@router.get("/{contract_id}/compliance", response_model=ContractComplianceResponse)
async def check_compliance(
    contract_id: uuid.UUID,
    _auth: User = require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
) -> Any:
    """Compliance history of a contract over the last 30 days."""
    contract = await db.get(DataContract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    asset = await db.get(Asset, contract.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Associated asset not found")

    results = await evaluate(db, contract, asset)
    compliance = await compliance_pct(db, contract.id)
    history = (
        (
            await db.execute(
                select(SLACheck)
                .where(
                    SLACheck.contract_id == contract.id,
                    SLACheck.checked_at >= datetime.now(UTC) - timedelta(days=WINDOW_DAYS),
                )
                .order_by(SLACheck.checked_at.desc())
                .limit(500)
            )
        )
        .scalars()
        .all()
    )

    def value(name: str, key: str) -> Any:
        return results.get(name, {}).get(key)

    return ContractComplianceResponse(
        contract_id=contract.id,
        asset_id=contract.asset_id,
        contract_name=contract.name,
        freshness_ok=value("freshness", "ok"),
        freshness_hours_actual=value("freshness", "actual"),
        freshness_hours_sla=contract.sla_freshness_hours,
        completeness_ok=value("completeness", "ok"),
        completeness_actual=value("completeness", "actual"),
        validity_ok=value("validity", "ok"),
        validity_actual=value("validity", "actual"),
        trust_score_ok=value("trust_score", "ok"),
        trust_score_actual=value("trust_score", "actual"),
        trust_score_sla=contract.sla_trust_score_min,
        error_budget_pct=round(100 - budget_consumed_pct(compliance), 2),
        compliance_pct_30d=compliance,
        history=[
            {"checked_at": h.checked_at.isoformat(), "compliant": h.compliant, "results": h.results} for h in history
        ],
        overall_compliant=all(r["ok"] for r in results.values()),
    )


@router.get("/{contract_id}/breaches", response_model=CursorPage[SLABreachResponse])
async def list_breaches(
    contract_id: uuid.UUID,
    pagination: dict = Depends(cursor_params),
    _auth: User = require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
) -> Any:
    """SLA breaches recorded against a contract."""
    contract = await db.get(DataContract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    query = select(SLABreach).where(SLABreach.contract_id == contract_id).order_by(SLABreach.detected_at.desc())

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_obj = await db.get(SLABreach, cursor_id)
            if cursor_obj:
                query = query.where(SLABreach.detected_at < cursor_obj.detected_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[SLABreachResponse.model_validate(b) for b in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )
