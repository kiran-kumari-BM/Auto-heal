
from datetime import datetime
from app.monitoring.recovery_controller import RecoveryController
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc

from app.database.database import SessionLocal
from app.database.models import ApprovalRequest, Incident
from app.monitoring.approval_service import ApprovalService
from app.monitoring.policy_engine import RecoveryPolicyEngine


router = APIRouter(
    prefix="/approvals",
    tags=["Recovery Approvals"],
)


class RecoveryRequestBody(BaseModel):
    action: str = "restart_container"


class ApprovalDecisionBody(BaseModel):
    decision: str
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/request/{incident_id}")
def request_recovery(
    incident_id: int,
    body: RecoveryRequestBody,
):
    session = SessionLocal()

    try:
        incident = (
            session.query(Incident)
            .filter(Incident.id == incident_id)
            .first()
        )

        if incident is None:
            raise HTTPException(
                status_code=404,
                detail="Incident not found.",
            )

        if incident.status != "open":
            raise HTTPException(
                status_code=409,
                detail="Recovery cannot be requested for a non-open incident.",
            )

        policy_engine = RecoveryPolicyEngine()

        policy_result = policy_engine.evaluate(
            session=session,
            container_id=incident.container_id,
            requested_action=body.action,
        )

        if not policy_result.get("allowed"):
            raise HTTPException(
                status_code=403,
                detail=policy_result["reason"],
            )

        if not policy_result.get("requires_approval"):
            raise HTTPException(
                status_code=409,
                detail=(
                    "This endpoint only creates human approval requests. "
                    "Automatic execution is not supported."
                ),
            )

        

        
        
        
        
        
        # Prevent duplicate pending approval requests.
        existing_request = (
            session.query(ApprovalRequest)
            .filter(
                ApprovalRequest.incident_id == incident.id,
                ApprovalRequest.action == body.action,
                ApprovalRequest.status == "pending",
            )
            .order_by(desc(ApprovalRequest.requested_at))
            .first()
        )

        if existing_request:
            return {
                "message": "A pending approval already exists.",
                "duplicate": True,
                "approval": {
                    "id": existing_request.id,
                    "incident_id": existing_request.incident_id,
                    "container_name": existing_request.container_name,
                    "action": existing_request.action,
                    "status": existing_request.status,
                    "requested_at": existing_request.requested_at.isoformat(),
                },
            }

        service = ApprovalService()

        request = service.create_request(
            session=session,
            incident_id=incident.id,
            policy_result=policy_result,
        )


        return {
            "message": "Recovery approval requested.",
            "approval": {
                "id": request.id,
                "incident_id": request.incident_id,
                "container_name": request.container_name,
                "action": request.action,
                "status": request.status,
                "requested_at": request.requested_at.isoformat(),
            },
        }

    except HTTPException:
        raise

    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Could not create approval request: {exc}",
        ) from exc

    finally:
        session.close()


@router.get("/")
def list_approvals(
    status: str = "pending",
    limit: int = 100,
):
    if status not in {
        "pending",
        "approved",
        "rejected",
        "executing",
        "executed",
        "failed",
        "all",
    }:
        raise HTTPException(
            status_code=400,
            detail="Invalid approval status.",
        )

    if not 1 <= limit <= 500:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 500.",
        )

    session = SessionLocal()

    try:
        query = session.query(ApprovalRequest)

        if status != "all":
            query = query.filter(
                ApprovalRequest.status == status
            )

        records = (
            query.order_by(desc(ApprovalRequest.requested_at))
            .limit(limit)
            .all()
        )

        return {
            "count": len(records),
            "approvals": [
                {
                    "id": item.id,
                    "incident_id": item.incident_id,
                    "container_name": item.container_name,
                    "action": item.action,
                    "status": item.status,
                    "requested_at": item.requested_at.isoformat(),
                    "decided_at": (
                        item.decided_at.isoformat()
                        if item.decided_at else None
                    ),
                    "decided_by": item.decided_by,
                    "decision_reason": item.decision_reason,
                }
                for item in records
            ],
        }

    finally:
        session.close()


@router.post("/{request_id}/decision")
def decide_approval(
    request_id: int,
    body: ApprovalDecisionBody,
):
    if body.decision not in {"approved", "rejected"}:
        raise HTTPException(
            status_code=400,
            detail="Decision must be approved or rejected.",
        )

    session = SessionLocal()

    try:
        service = ApprovalService()

        request = service.decide_request(
            session=session,
            request_id=request_id,
            decision=body.decision,
            actor="local-operator",
            reason=body.reason,
        )

        return {
            "message": f"Approval request {body.decision}.",
            "approval": {
                "id": request.id,
                "incident_id": request.incident_id,
                "container_name": request.container_name,
                "action": request.action,
                "status": request.status,
                "decided_by": request.decided_by,
                "decision_reason": request.decision_reason,
            },
            "recovery_executed": False,
        }

    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Could not process approval decision: {exc}",
        ) from exc

    finally:
        session.close()



@router.post("/{request_id}/execute")
def execute_approved_recovery(request_id: int):
    session = SessionLocal()

    try:
        controller = RecoveryController()

        result = controller.execute(
            session=session,
            approval_request_id=request_id,
        )

        return result

    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Recovery execution failed: {exc}",
        ) from exc

    finally:
        session.close()
