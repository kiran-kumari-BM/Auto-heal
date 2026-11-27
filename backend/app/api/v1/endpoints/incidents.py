
from fastapi import APIRouter, Query
from sqlalchemy import desc

from app.database.database import SessionLocal
from app.database.models import Incident

router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"],
)


@router.get("/")
def list_incidents(
    status: str = Query(default="open"),
    limit: int = Query(default=100, ge=1, le=500),
):
    session = SessionLocal()

    try:
        query = session.query(Incident)

        if status != "all":
            query = query.filter(Incident.status == status)

        records = (
            query.order_by(desc(Incident.last_seen))
            .limit(limit)
            .all()
        )

        return {
            "count": len(records),
            "incidents": [
                {
                    "id": item.id,
                    "container_id": item.container_id,
                    "container_name": item.container_name,
                    "metric_name": item.metric_name,
                    "severity": item.severity,
                    "observed_value": item.observed_value,
                    "threshold_value": item.threshold_value,
                    "consecutive_samples": item.consecutive_samples,
                    "description": item.description,
                    "status": item.status,
                    "first_seen": item.first_seen.isoformat(),
                    "last_seen": item.last_seen.isoformat(),
                    "resolved_at": (
                        item.resolved_at.isoformat()
                        if item.resolved_at else None
                    ),
                    "resolution_reason": item.resolution_reason,
                }
                for item in records
            ],
        }

    finally:
        session.close()
