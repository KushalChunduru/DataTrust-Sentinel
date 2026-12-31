"""Data contracts: evaluate SLAs, record breaches, raise incidents and track the error budget."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.contract import DataContract, SLABreach, SLACheck
from app.models.incident import Incident
from app.services.data_access import recent_snapshots
from app.services.event_bus import EventType, emit
from app.services.validation import compute_trust

logger = logging.getLogger(__name__)

WINDOW_DAYS = 30
COMPLIANCE_TARGET_PCT = 99.0  # the error budget is the remaining 1% of checks
BUDGET_WARNING_PCT, BUDGET_CRITICAL_PCT = 95.0, 99.0
SEVERITY_BY_CRITICALITY = {1: "low", 2: "medium", 3: "high", 4: "critical"}


async def evaluate(db: AsyncSession, contract: DataContract, asset: Asset) -> dict[str, dict[str, Any]]:
    """Each SLA the contract sets, as {type: {ok, actual, threshold}}. Reads only.

    ``ok`` is False when there is nothing to judge by: an asset that was never
    profiled cannot be called fresh, complete or valid.
    """
    results: dict[str, dict[str, Any]] = {}
    snapshots = await recent_snapshots(db, asset.id, 1)

    if contract.sla_freshness_hours is not None:
        hours = None
        if snapshots:
            hours = (datetime.now(UTC) - snapshots[0].captured_at).total_seconds() / 3600
        results["freshness"] = {
            "actual": None if hours is None else round(hours, 2),
            "threshold": contract.sla_freshness_hours,
            "ok": hours is not None and hours <= contract.sla_freshness_hours,
        }

    wanted = {
        "completeness": contract.sla_completeness_pct,
        "validity": contract.sla_validity_pct,
        "trust_score": contract.sla_trust_score_min,
    }
    if any(v is not None for v in wanted.values()):
        trust = await compute_trust(db, asset)
        actuals = {d["name"]: d["score"] for d in trust["dimensions"]}
        actuals["trust_score"] = trust["overall"]
        # Without a profile or rules, a dimension scores 100 for lack of evidence; do not count that.
        known = bool(snapshots) or bool(trust["dimension_scores_from_rules"])
        for name, threshold in wanted.items():
            if threshold is not None:
                results[name] = {
                    "actual": actuals.get(name) if known else None,
                    "threshold": threshold,
                    "ok": known and actuals.get(name, 0) >= threshold,
                }
    return results


async def compliance_pct(db: AsyncSession, contract_id: uuid.UUID, days: int = WINDOW_DAYS) -> float:
    row = (
        await db.execute(
            select(func.count(SLACheck.id), func.count(SLACheck.id).filter(SLACheck.compliant.is_(True))).where(
                SLACheck.contract_id == contract_id,
                SLACheck.checked_at >= datetime.now(UTC) - timedelta(days=days),
            )
        )
    ).one()
    total, compliant = row
    return round(100 * compliant / total, 2) if total else 100.0


def budget_consumed_pct(compliance: float) -> float:
    return round(min(100.0, (100 - compliance) / (100 - COMPLIANCE_TARGET_PCT) * 100), 2)


def _escalation(contract: DataContract) -> str:
    if not contract.escalation_chain:
        return ""
    steps = "; ".join(f"{step}: {who}" for step, who in contract.escalation_chain.items())
    return f". Escalation: {steps}"


async def check_contract(db: AsyncSession, contract: DataContract) -> int:
    """Evaluate one contract and return the number of new breaches."""
    asset = await db.get(Asset, contract.asset_id)
    if not asset:
        return 0
    results = await evaluate(db, contract, asset)
    before = budget_consumed_pct(await compliance_pct(db, contract.id))
    now = datetime.now(UTC)
    db.add(
        SLACheck(
            contract_id=contract.id, compliant=all(r["ok"] for r in results.values()), results=results, checked_at=now
        )
    )

    open_breaches = {
        b.breach_type: b
        for b in (
            await db.execute(
                select(SLABreach).where(SLABreach.contract_id == contract.id, SLABreach.resolved_at.is_(None))
            )
        ).scalars()
    }
    created = 0
    for breach_type, result in results.items():
        breach = open_breaches.get(breach_type)
        if result["ok"]:
            if breach:
                breach.resolved_at = now
            continue
        if breach:
            continue  # already open; one incident per episode
        severity = SEVERITY_BY_CRITICALITY.get(asset.criticality, "medium")
        incident = Incident(
            org_id=contract.org_id,
            title=f"SLA breach: {contract.name} ({breach_type})"[:500],
            description=f"{asset.name}: {breach_type} is {result['actual']}, the contract requires "
            f"{result['threshold']}. Owner: {contract.owner}{_escalation(contract)}",
            severity=severity,
            linked_asset_ids=[asset.id],
        )
        db.add(incident)
        await db.flush()
        db.add(
            SLABreach(
                contract_id=contract.id,
                breach_type=breach_type,
                threshold_value=result["threshold"],
                actual_value=result["actual"] if result["actual"] is not None else -1.0,
                incident_id=incident.id,
            )
        )
        emit(
            db,
            EventType.INCIDENT_CREATED,
            "incident",
            incident.id,
            incident.title,
            severity=severity,
            asset_name=asset.name,
            org_id=str(contract.org_id),
            escalation_chain=contract.escalation_chain,
        )
        created += 1

    await db.flush()
    after = budget_consumed_pct(await compliance_pct(db, contract.id))
    for level, limit in (("critical", BUDGET_CRITICAL_PCT), ("warning", BUDGET_WARNING_PCT)):
        if before < limit <= after:
            emit(
                db,
                EventType.INCIDENT_CREATED,
                "data_contract",
                contract.id,
                f"Error budget of {contract.name} is {after}% consumed",
                severity=level,
                org_id=str(contract.org_id),
            )
            break
    return created


async def check_all_contracts(db: AsyncSession, only_due: bool = True) -> int:
    now = datetime.now(UTC)
    contracts = (await db.execute(select(DataContract).where(DataContract.is_active.is_(True)))).scalars().all()
    breaches = 0
    for contract in contracts:
        if contract.effective_from and contract.effective_from > now:
            continue
        if contract.effective_until and contract.effective_until < now:
            continue
        if only_due:
            last = (
                await db.execute(select(func.max(SLACheck.checked_at)).where(SLACheck.contract_id == contract.id))
            ).scalar()
            # One minute of slack so a 15-minute job does not skip every other run.
            if last and now - last < timedelta(minutes=contract.check_frequency_minutes - 1):
                continue
        breaches += await check_contract(db, contract)
    await db.commit()
    return breaches
