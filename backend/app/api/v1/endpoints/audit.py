
import json
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import desc, or_

from app.database.database import SessionLocal
from app.database.models import AuditEvent

router = APIRouter(
    prefix="/audit",
    tags=["Audit Log"],
)


def _serialize_audit_event(event: AuditEvent) -> dict[str, Any]:
    parsed_details = event.details
    try:
        parsed_details = json.loads(event.details)
    except Exception:
        pass

    return {
        "id": event.id,
        "event_type": event.event_type,
        "resource_type": event.resource_type,
        "resource_id": event.resource_id,
        "actor": event.actor,
        "timestamp": event.timestamp.isoformat() if event.timestamp else None,
        "details": parsed_details,
    }


@router.get("/events")
def list_audit_events(
    event_type: Optional[str] = Query(default=None),
    resource_type: Optional[str] = Query(default=None),
    resource_id: Optional[str] = Query(default=None),
    container_reference: Optional[str] = Query(default=None),
    incident_id: Optional[int] = Query(default=None),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """
    List immutable, append-only historical audit events with multi-attribute filtering.
    No mutation endpoints are provided, guaranteeing audit trail integrity.
    """
    session = SessionLocal()

    try:
        query = session.query(AuditEvent)

        if event_type:
            query = query.filter(AuditEvent.event_type == event_type)

        if resource_type:
            query = query.filter(AuditEvent.resource_type == resource_type)

        if resource_id:
            query = query.filter(AuditEvent.resource_id == resource_id)

        if container_reference:
            query = query.filter(
                or_(
                    AuditEvent.resource_id == container_reference,
                    AuditEvent.details.contains(container_reference),
                )
            )

        if incident_id is not None:
            query = query.filter(
                or_(
                    AuditEvent.details.contains(f'"incident_id": {incident_id}'),
                    AuditEvent.details.contains(f'"incident_id": "{incident_id}"'),
                )
            )

        if from_date:
            try:
                parsed_from = datetime.fromisoformat(
                    from_date.replace("Z", "+00:00").replace(" ", "+")
                )
                query = query.filter(AuditEvent.timestamp >= parsed_from)
            except Exception:
                pass

        if to_date:
            try:
                parsed_to = datetime.fromisoformat(
                    to_date.replace("Z", "+00:00").replace(" ", "+")
                )
                query = query.filter(AuditEvent.timestamp <= parsed_to)
            except Exception:
                pass


        total_count = query.count()
        records = (
            query.order_by(desc(AuditEvent.timestamp))
            .offset(offset)
            .limit(limit)
            .all()
        )

        return {
            "total": total_count,
            "count": len(records),
            "offset": offset,
            "limit": limit,
            "events": [_serialize_audit_event(e) for e in records],
        }

    finally:
        session.close()


@router.get("/events/{event_id}")
def get_audit_event(event_id: int):
    """Retrieve an immutable audit event by its unique identifier."""
    session = SessionLocal()

    try:
        record = (
            session.query(AuditEvent)
            .filter(AuditEvent.id == event_id)
            .first()
        )

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Audit event not found.",
            )

        return _serialize_audit_event(record)

    finally:
        session.close()
