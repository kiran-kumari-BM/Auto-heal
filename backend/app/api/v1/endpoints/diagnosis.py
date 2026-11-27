
from fastapi import APIRouter, HTTPException

from app.database.database import SessionLocal
from app.monitoring.diagnosis import diagnose_incident

router = APIRouter(
    prefix="/incidents",
    tags=["Root Cause Analysis"],
)


@router.get("/{incident_id}/diagnosis")
def get_incident_diagnosis(incident_id: int):
    session = SessionLocal()

    try:
        result = diagnose_incident(session, incident_id)

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Incident not found",
            )

        return result

    finally:
        session.close()
