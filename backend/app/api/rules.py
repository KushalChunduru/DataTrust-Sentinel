import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.models.rule import Rule, RuleVersion
from app.models.validation import ValidationResult, ValidationRun
from app.schemas.common import CursorPage
from app.schemas.rule import RuleCreate, RuleResponse, RuleUpdate, ValidationResultResponse, ValidationRunResponse

router = APIRouter()


@router.get("", response_model=CursorPage[RuleResponse])
async def list_rules(
    asset_id: uuid.UUID | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    org_id = get_default_org_id()
    query = select(Rule).where(Rule.org_id == org_id).order_by(Rule.created_at.desc())
    if asset_id:
        query = query.where(Rule.asset_id == asset_id)

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_rule = await db.get(Rule, cursor_id)
            if cursor_rule:
                query = query.where(Rule.created_at < cursor_rule.created_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[RuleResponse.model_validate(r) for r in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("", response_model=RuleResponse, status_code=201)
async def create_rule(body: RuleCreate, db: AsyncSession = Depends(get_session)):
    org_id = get_default_org_id()
    rule = Rule(
        org_id=org_id,
        name=body.name,
        description=body.description,
        rule_type=body.rule_type,
        severity=body.severity,
        asset_id=body.asset_id,
        column_id=body.column_id,
        parameters=body.parameters,
    )
    db.add(rule)
    await db.flush()

    version = RuleVersion(
        rule_id=rule.id,
        version=1,
        parameters=body.parameters,
        severity=body.severity,
    )
    db.add(version)
    await db.flush()
    await db.refresh(rule)
    return RuleResponse.model_validate(rule)


@router.get("/{rule_id}", response_model=RuleResponse)
async def get_rule(rule_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    rule = await db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return RuleResponse.model_validate(rule)


@router.put("/{rule_id}", response_model=RuleResponse)
async def update_rule(
    rule_id: uuid.UUID,
    body: RuleUpdate,
    db: AsyncSession = Depends(get_session),
):
    rule = await db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    update_data = body.model_dump(exclude_unset=True)

    if "parameters" in update_data or "severity" in update_data:
        rule.current_version += 1
        version = RuleVersion(
            rule_id=rule.id,
            version=rule.current_version,
            parameters=update_data.get("parameters", rule.parameters),
            severity=update_data.get("severity", rule.severity),
        )
        db.add(version)

    for field, value in update_data.items():
        setattr(rule, field, value)

    await db.flush()
    await db.refresh(rule)
    return RuleResponse.model_validate(rule)


@router.delete("/{rule_id}", status_code=204)
async def delete_rule(rule_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    rule = await db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    await db.delete(rule)


@router.get("/{rule_id}/results", response_model=list[ValidationResultResponse])
async def get_rule_results(
    rule_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
):
    result = await db.execute(
        select(ValidationResult)
        .where(ValidationResult.rule_id == rule_id)
        .order_by(ValidationResult.created_at.desc())
        .limit(100)
    )
    return [ValidationResultResponse.model_validate(r) for r in result.scalars().all()]
