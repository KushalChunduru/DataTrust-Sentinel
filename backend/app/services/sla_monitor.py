"""SLA monitoring service — checks active data contracts for breaches."""

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.contract import DataContract, SLABreach

logger = logging.getLogger(__name__)


async def check_all_contracts(db: AsyncSession) -> int:
    result = await db.execute(select(DataContract).where(DataContract.is_active == True))
    contracts = list(result.scalars().all())
    breach_count = 0
    for contract in contracts:
        breach_count += await _check_contract(db, contract)
    await db.commit()
    return breach_count


async def _check_contract(db: AsyncSession, contract: DataContract) -> int:
    asset = await db.get(Asset, contract.asset_id)
    if not asset:
        return 0

    now = datetime.now(timezone.utc)
    breaches = 0

    if contract.sla_freshness_hours and hasattr(asset, "last_profiled_at") and asset.last_profiled_at:
        delta = now - asset.last_profiled_at.replace(tzinfo=timezone.utc)
        hours = delta.total_seconds() / 3600
        if hours > contract.sla_freshness_hours:
            await _create_breach(db, contract.id, "freshness", contract.sla_freshness_hours, hours)
            breaches += 1

    if contract.sla_trust_score_min and hasattr(asset, "trust_score") and asset.trust_score:
        score = float(asset.trust_score)
        if score < contract.sla_trust_score_min:
            await _create_breach(db, contract.id, "trust_score", contract.sla_trust_score_min, score)
            breaches += 1

    return breaches


async def _create_breach(
    db: AsyncSession, contract_id, breach_type: str, threshold: float, actual: float
) -> SLABreach:
    breach = SLABreach(
        contract_id=contract_id,
        breach_type=breach_type,
        threshold_value=threshold,
        actual_value=actual,
    )
    db.add(breach)
    logger.warning("SLA breach: %s — threshold=%.2f actual=%.2f", breach_type, threshold, actual)
    return breach
