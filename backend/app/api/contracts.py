"""Data Contract and SLA management endpoints."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.models.asset import Asset
from app.models.contract import DataContract, SLABreach
from app.schemas.contract import (
    ContractComplianceResponse,
    ContractCreate,
    ContractResponse,
    ContractUpdate,
    SLABreachResponse,
)
from app.schemas.common import CursorPage

router = APIRouter()


@router.get("", response_model=CursorPage[ContractResponse])
async def list_contracts(
    asset_id: uuid.UUID | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: dict = Depends(cursor_params),
    _auth=require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
):
    query = select(DataContract).order_by(DataContract.created_at.desc())
    if asset_id:
        query = query.where(DataContract.asset_id == asset_id)
    if is_active is not None:
        query = query.where(DataContract.is_active == is_active)

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_obj = await db.get(DataContract, cursor_id)
            if cursor_obj:
                query = query.where(DataContract.created_at < cursor_obj.created_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[ContractResponse.model_validate(c) for c in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("", response_model=ContractResponse, status_code=201)
async def create_contract(
    body: ContractCreate,
    _auth=require_permission("rules", "c"),
    db: AsyncSession = Depends(get_session),
):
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
    _auth=require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
):
    contract = await db.get(DataContract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    return ContractResponse.model_validate(contract)


@router.put("/{contract_id}", response_model=ContractResponse)
async def update_contract(
    contract_id: uuid.UUID,
    body: ContractUpdate,
    _auth=require_permission("rules", "u"),
    db: AsyncSession = Depends(get_session),
):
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
    _auth=require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
):
    contract = await db.get(DataContract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    asset = await db.get(Asset, contract.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Associated asset not found")

    now = datetime.now(timezone.utc)
    freshness_ok = None
    freshness_hours_actual = None
    if contract.sla_freshness_hours and hasattr(asset, "last_profiled_at") and asset.last_profiled_at:
        delta = now - asset.last_profiled_at.replace(tzinfo=timezone.utc)
        freshness_hours_actual = delta.total_seconds() / 3600
        freshness_ok = freshness_hours_actual <= contract.sla_freshness_hours

    trust_score_ok = None
    trust_score_actual = None
    if contract.sla_trust_score_min and hasattr(asset, "trust_score"):
        trust_score_actual = float(asset.trust_score) if asset.trust_score else 0.0
        trust_score_ok = trust_score_actual >= contract.sla_trust_score_min

    # Error budget: % of SLA checks that passed in rolling window
    breach_query = select(SLABreach).where(SLABreach.contract_id == contract_id)
    breach_result = await db.execute(breach_query)
    total_breaches = len(list(breach_result.scalars().all()))
    error_budget_pct = max(0.0, 100.0 - (total_breaches * 2.0)) if total_breaches else 100.0

    checks = [c for c in [freshness_ok, trust_score_ok] if c is not None]
    overall = all(checks) if checks else True

    return ContractComplianceResponse(
        contract_id=contract.id,
        asset_id=contract.asset_id,
        contract_name=contract.name,
        freshness_ok=freshness_ok,
        freshness_hours_actual=freshness_hours_actual,
        freshness_hours_sla=contract.sla_freshness_hours,
        trust_score_ok=trust_score_ok,
        trust_score_actual=trust_score_actual,
        trust_score_sla=contract.sla_trust_score_min,
        error_budget_pct=error_budget_pct,
        overall_compliant=overall,
    )


@router.get("/{contract_id}/breaches", response_model=CursorPage[SLABreachResponse])
async def list_breaches(
    contract_id: uuid.UUID,
    pagination: dict = Depends(cursor_params),
    _auth=require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
):
    contract = await db.get(DataContract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    query = (
        select(SLABreach)
        .where(SLABreach.contract_id == contract_id)
        .order_by(SLABreach.detected_at.desc())
    )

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
