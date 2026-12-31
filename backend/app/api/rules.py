import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.auth import require_permission
from app.models.asset import Asset, Column
from app.models.rule import Rule, RuleVersion
from app.models.validation import ValidationResult
from app.schemas.common import CursorPage, RequestModel
from app.schemas.rule import RuleCreate, RuleResponse, RuleUpdate, ValidationResultResponse
from app.services.gx_exporter import export_rules_to_gx
from app.services.rule_templates import create_rule_from_template, list_templates
from app.services.validation import run_rules, update_trust_score

router = APIRouter()


class RuleFromTemplateRequest(RequestModel):
    template_id: str
    asset_id: uuid.UUID
    column_name: str | None = None
    overrides: dict[str, Any] = Field(default_factory=dict)


@router.get("", response_model=CursorPage[RuleResponse])
async def list_rules(
    user=require_permission("rules", "r"),
    asset_id: uuid.UUID | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    """List quality rules."""
    query = select(Rule).where(Rule.org_id == user.org_id).order_by(Rule.created_at.desc())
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
async def create_rule(
    body: RuleCreate, _auth=require_permission("rules", "c"), db: AsyncSession = Depends(get_session)
):
    """Create a quality rule on an asset or column."""
    rule = Rule(
        org_id=_auth.org_id,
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


@router.get("/export/gx")
async def export_gx(
    asset_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("rules", "r"),
):
    """Export rules as a Great Expectations ExpectationSuite JSON."""
    org_id = _auth.org_id
    result = await db.execute(
        select(Rule).where(Rule.org_id == org_id, Rule.asset_id == asset_id, Rule.enabled.is_(True))
    )
    rules = result.scalars().all()
    names = await db.execute(select(Column.id, Column.name).where(Column.asset_id == asset_id))
    column_names = {row[0]: row[1] for row in names.all()}
    rules_data = [
        {
            "id": str(r.id),
            "name": r.name,
            "rule_type": r.rule_type,
            "severity": r.severity,
            "parameters": {"column": column_names.get(r.column_id), **r.parameters},
        }
        for r in rules
    ]
    suite_name = f"datatrust_{asset_id}"
    return export_rules_to_gx(rules_data, suite_name)


@router.get("/templates")
async def get_rule_templates(
    _auth=require_permission("rules", "r"),
):
    """List available rule templates."""
    return list_templates()


@router.post("/from-template", response_model=RuleResponse, status_code=201)
async def create_from_template(
    body: RuleFromTemplateRequest,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("rules", "c"),
):
    """Create a rule from a pre-built template."""
    try:
        rule_data = create_rule_from_template(
            template_id=body.template_id,
            asset_id=str(body.asset_id),
            column_name=body.column_name,
            overrides=body.overrides,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    if rule_data is None:
        raise HTTPException(status_code=404, detail=f"Template '{body.template_id}' not found")
    if await db.get(Asset, body.asset_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    org_id = _auth.org_id
    rule = Rule(
        org_id=org_id,
        name=rule_data["name"],
        description=rule_data["description"],
        rule_type=rule_data["rule_type"],
        severity=rule_data["severity"],
        asset_id=body.asset_id,
        column_id=None,
        parameters=rule_data["parameters"],
    )
    db.add(rule)
    await db.flush()

    version = RuleVersion(
        rule_id=rule.id,
        version=1,
        parameters=rule_data["parameters"],
        severity=rule_data["severity"],
    )
    db.add(version)
    await db.flush()
    await db.refresh(rule)
    return RuleResponse.model_validate(rule)


@router.get("/{rule_id}", response_model=RuleResponse)
async def get_rule(rule_id: uuid.UUID, user=require_permission("rules", "r"), db: AsyncSession = Depends(get_session)):
    """Get one rule."""
    rule = await db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return RuleResponse.model_validate(rule)


@router.put("/{rule_id}", response_model=RuleResponse)
async def update_rule(
    rule_id: uuid.UUID,
    body: RuleUpdate,
    _auth=require_permission("rules", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Update a rule; each change creates a new version."""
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
async def delete_rule(
    rule_id: uuid.UUID, _auth=require_permission("rules", "d"), db: AsyncSession = Depends(get_session)
):
    """Delete a rule and its results."""
    rule = await db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    # Results do not cascade from the rule; its run totals stay as history.
    await db.execute(delete(ValidationResult).where(ValidationResult.rule_id == rule.id))
    await db.delete(rule)


@router.get("/{rule_id}/results", response_model=list[ValidationResultResponse])
async def get_rule_results(
    rule_id: uuid.UUID,
    user=require_permission("rules", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Validation history of a rule."""
    result = await db.execute(
        select(ValidationResult)
        .where(ValidationResult.rule_id == rule_id)
        .order_by(ValidationResult.created_at.desc())
        .limit(100)
    )
    return [ValidationResultResponse.model_validate(r) for r in result.scalars().all()]


@router.post("/{rule_id}/execute")
async def execute_single_rule(
    rule_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("rules", "u"),
):
    """Execute a single rule, store the result and refresh the asset's trust score."""
    rule = await db.get(Rule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    asset = await db.get(Asset, rule.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    run, outcomes = await run_rules(db, get_default_org_id(), asset, [rule])
    result = outcomes[0][1]
    trust = await update_trust_score(db, asset)

    return {
        "rule_id": str(rule.id),
        "rule_name": rule.name,
        "rule_type": rule.rule_type,
        "validation_run_id": str(run.id),
        "status": result.status,
        "actual_value": result.actual_value,
        "expected_value": result.expected_value,
        "details": result.details,
        "execution_time_ms": result.execution_time_ms,
        "trust_score": trust["overall"],
    }
