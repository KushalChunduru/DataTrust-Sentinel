import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.models.incident import Incident, IncidentEvent
from app.schemas.common import CursorPage
from app.schemas.incident import IncidentCreate, IncidentEventResponse, IncidentResponse, IncidentUpdate
from app.services.event_bus import EventType, emit

router = APIRouter()


@router.get("", response_model=CursorPage[IncidentResponse])
async def list_incidents(
    user=require_permission("incidents", "r"),
    status: str | None = Query(None),
    severity: str | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    """List incidents."""
    query = select(Incident).where(Incident.org_id == user.org_id).order_by(Incident.created_at.desc())

    if status:
        query = query.where(Incident.status == status)
    if severity:
        query = query.where(Incident.severity == severity)

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_inc = await db.get(Incident, cursor_id)
            if cursor_inc:
                query = query.where(Incident.created_at < cursor_inc.created_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[IncidentResponse.model_validate(i) for i in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("", response_model=IncidentResponse, status_code=201)
async def create_incident(
    body: IncidentCreate, _auth=require_permission("incidents", "c"), db: AsyncSession = Depends(get_session)
):
    """Open an incident."""
    incident = Incident(
        org_id=_auth.org_id,
        title=body.title,
        description=body.description,
        severity=body.severity,
        assigned_to=body.assigned_to,
        linked_anomaly_ids=body.linked_anomaly_ids,
        linked_asset_ids=body.linked_asset_ids,
    )
    db.add(incident)
    await db.flush()
    await db.refresh(incident)
    db.add(
        IncidentEvent(
            incident_id=incident.id, event_type="created", actor_id=_auth.id, payload={"severity": incident.severity}
        )
    )
    emit(db, EventType.INCIDENT_CREATED, "incident", incident.id, incident.title, severity=incident.severity)
    return IncidentResponse.model_validate(incident)


@router.get("/{incident_id}", response_model=IncidentResponse)
async def get_incident(
    incident_id: uuid.UUID, user=require_permission("incidents", "r"), db: AsyncSession = Depends(get_session)
):
    """Get one incident."""
    incident = await db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return IncidentResponse.model_validate(incident)


@router.put("/{incident_id}", response_model=IncidentResponse)
async def update_incident(
    incident_id: uuid.UUID,
    body: IncidentUpdate,
    _auth=require_permission("incidents", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Update an incident's status, severity or assignee."""
    incident = await db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    update_data = body.model_dump(exclude_unset=True)

    if update_data.get("status") == "resolved" and incident.status != "resolved":
        update_data["resolved_at"] = datetime.now(UTC)
        emit(db, EventType.INCIDENT_RESOLVED, "incident", incident.id, incident.title, severity=incident.severity)

    changes = {
        field: {"from": str(getattr(incident, field)), "to": str(value)}
        for field, value in update_data.items()
        if field != "resolved_at" and getattr(incident, field) != value
    }
    if changes:
        db.add(
            IncidentEvent(
                incident_id=incident.id,
                actor_id=_auth.id,
                payload=changes,
                event_type="status_changed" if "status" in changes else "updated",
            )
        )

    for field, value in update_data.items():
        setattr(incident, field, value)

    await db.flush()
    await db.refresh(incident)
    return IncidentResponse.model_validate(incident)


@router.get("/{incident_id}/events", response_model=list[IncidentEventResponse])
async def list_incident_events(
    incident_id: uuid.UUID,
    user=require_permission("incidents", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Timeline of an incident."""
    result = await db.execute(
        select(IncidentEvent).where(IncidentEvent.incident_id == incident_id).order_by(IncidentEvent.created_at)
    )
    return [IncidentEventResponse.model_validate(e) for e in result.scalars().all()]


@router.get("/dashboard/slo")
async def slo_dashboard(user=require_permission("incidents", "r"), db: AsyncSession = Depends(get_session)):
    """Incident counts and response times."""
    result = await db.execute(
        select(
            Incident.severity,
            Incident.status,
            func.count(Incident.id),
        )
        .where(Incident.org_id == user.org_id)
        .group_by(Incident.severity, Incident.status)
    )
    rows = result.all()

    summary: dict[str, dict[str, int]] = {}
    for severity, status, count in rows:
        if severity not in summary:
            summary[severity] = {}
        summary[severity][status] = count

    return {"slo_summary": summary}
