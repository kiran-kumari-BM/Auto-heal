
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc

from app.database.database import SessionLocal
from app.database.models import RecoveryResult
from app.monitoring.recovery_controller import RecoveryController

router = APIRouter(
    prefix="/recovery",
    tags=["Recovery Results & Decision Intelligence"],
)


class RecoveryPreviewRequest(BaseModel):
    approval_request_id: Optional[int] = None
    incident_id: Optional[int] = None
    action: str = Field(default="restart_container")


@router.post("/preview")
def preview_recovery_action(body: RecoveryPreviewRequest):
    """
    Dry-run evaluation of a proposed recovery action.
    Evaluates policy authorization, cooldown eligibility, container scope, concurrency locks,
    expected downtime, blast radius, and pre-flight safety checks without mutating Docker state.
    """
    if body.approval_request_id is None and body.incident_id is None:
        raise HTTPException(
            status_code=400,
            detail="Either approval_request_id or incident_id must be provided for preview.",
        )

    session = SessionLocal()
    try:
        controller = RecoveryController()
        return controller.preview(
            session=session,
            approval_request_id=body.approval_request_id,
            incident_id=body.incident_id,
            action=body.action,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Preview evaluation failed: {exc}")
    finally:
        session.close()


@router.get("/preview/{approval_id}")
def preview_approval_recovery(approval_id: int):
    """Dry-run impact and safety preview for a specific pending or approved request."""
    session = SessionLocal()
    try:
        controller = RecoveryController()
        return controller.preview(
            session=session,
            approval_request_id=approval_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Preview evaluation failed: {exc}")
    finally:
        session.close()


def _serialize_result(item: RecoveryResult) -> dict:
    duration_seconds = None
    if item.started_at and item.completed_at:
        try:
            duration_seconds = round(
                (item.completed_at - item.started_at).total_seconds(), 2
            )
        except Exception:
            duration_seconds = None

    return {
        "id": item.id,
        "approval_request_id": item.approval_request_id,
        "incident_id": item.incident_id,
        "container_id": item.container_id,
        "container_name": item.container_name,
        "action": item.action,
        "status": item.status,
        "started_at": (
            item.started_at.isoformat() if item.started_at else None
        ),
        "completed_at": (
            item.completed_at.isoformat() if item.completed_at else None
        ),
        "duration_seconds": duration_seconds,
        "health_before": item.health_before,
        "health_after": item.health_after,
        "error_message": item.error_message,
    }


@router.get("/results")
def list_recovery_results(
    container_name: Optional[str] = Query(default=None),
    incident_id: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """List historical recovery attempts with flexible filtering and pagination."""
    session = SessionLocal()

    try:
        query = session.query(RecoveryResult)

        if container_name:
            query = query.filter(
                RecoveryResult.container_name == container_name
            )

        if incident_id is not None:
            query = query.filter(
                RecoveryResult.incident_id == incident_id
            )

        if status:
            query = query.filter(
                RecoveryResult.status == status
            )

        total_count = query.count()
        records = (
            query.order_by(desc(RecoveryResult.started_at))
            .offset(offset)
            .limit(limit)
            .all()
        )

        return {
            "total": total_count,
            "count": len(records),
            "offset": offset,
            "limit": limit,
            "results": [_serialize_result(r) for r in records],
        }

    finally:
        session.close()


@router.get("/results/{result_id}")
def get_recovery_result(result_id: int):
    """Retrieve detailed execution result for a specific recovery attempt."""
    session = SessionLocal()

    try:
        record = (
            session.query(RecoveryResult)
            .filter(RecoveryResult.id == result_id)
            .first()
        )

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Recovery result not found.",
            )

        return _serialize_result(record)

    finally:
        session.close()
