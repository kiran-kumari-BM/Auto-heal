
import json
from datetime import datetime, timezone

from app.database.models import ApprovalRequest, AuditEvent


class ApprovalService:

    def create_request(
        self,
        session,
        incident_id: int,
        policy_result: dict,
    ):
        if not policy_result.get("allowed"):
            raise ValueError("Recovery policy did not permit this action.")

        if not policy_result.get("requires_approval"):
            raise ValueError(
                "This service only creates human approval requests."
            )

        request = ApprovalRequest(
            incident_id=incident_id,
            container_id=policy_result["container_id"],
            container_name=policy_result["container_name"],
            action=policy_result["action"],
            policy_id=policy_result["policy_id"],
            status="pending",
        )

        session.add(request)
        session.flush()

        event = AuditEvent(
            event_type="recovery_approval_requested",
            resource_type="approval_request",
            resource_id=str(request.id),
            actor="autoheal",
            details=json.dumps({
                "incident_id": incident_id,
                "container_name": request.container_name,
                "action": request.action,
                "policy_id": request.policy_id,
            }),
            timestamp=datetime.now(timezone.utc),
        )

        session.add(event)
        session.commit()
        session.refresh(request)

        return request

    def decide_request(
        self,
        session,
        request_id: int,
        decision: str,
        actor: str,
        reason: str,
    ):
        if decision not in {"approved", "rejected"}:
            raise ValueError("Decision must be approved or rejected.")

        request = (
            session.query(ApprovalRequest)
            .filter(ApprovalRequest.id == request_id)
            .with_for_update()
            .first()
        )

        if request is None:
            raise ValueError("Approval request not found.")

        if request.status != "pending":
            raise ValueError(
                f"Request is already {request.status}."
            )

        request.status = decision
        request.decided_at = datetime.now(timezone.utc)
        request.decided_by = actor
        request.decision_reason = reason

        event = AuditEvent(
            event_type=f"recovery_{decision}",
            resource_type="approval_request",
            resource_id=str(request.id),
            actor=actor,
            details=json.dumps({
                "container_name": request.container_name,
                "action": request.action,
                "reason": reason,
            }),
            timestamp=datetime.now(timezone.utc),
        )

        session.add(event)
        session.commit()
        session.refresh(request)

        return request

    def acquire_for_execution(
        self,
        session,
        approval_request_id: int,
    ) -> ApprovalRequest:
        """
        Atomically transition an approval request from 'approved' to 'executing'.
        Guarantees single-use execution and prevents concurrent race conditions.
        """
        from sqlalchemy import update

        stmt = (
            update(ApprovalRequest)
            .where(
                ApprovalRequest.id == approval_request_id,
                ApprovalRequest.status == "approved",
            )
            .values(status="executing")
        )
        result = session.execute(stmt)
        session.commit()

        if result.rowcount == 0:
            current = (
                session.query(ApprovalRequest)
                .filter(ApprovalRequest.id == approval_request_id)
                .first()
            )
            if current is None:
                raise ValueError("Approval request not found.")
            if current.status == "executing":
                raise ValueError("Approval request is already currently executing.")
            if current.status == "executed":
                raise ValueError(
                    "Approval request has already been executed (single-use)."
                )
            if current.status == "failed":
                raise ValueError(
                    "Approval request has already failed and cannot be re-executed."
                )
            if current.status == "rejected":
                raise ValueError("Approval request was rejected.")
            raise ValueError(
                f"Approval request status is '{current.status}', expected 'approved'."
            )

        return (
            session.query(ApprovalRequest)
            .filter(ApprovalRequest.id == approval_request_id)
            .first()
        )

    def mark_executed(self, session, approval_request_id: int) -> None:
        """Mark approval request as executed (terminal success)."""
        from sqlalchemy import update

        session.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == approval_request_id)
            .values(status="executed")
        )
        session.commit()

    def mark_failed(self, session, approval_request_id: int) -> None:
        """Mark approval request as failed (terminal failure)."""
        from sqlalchemy import update

        session.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == approval_request_id)
            .values(status="failed")
        )
        session.commit()

    def revert_to_approved(self, session, approval_request_id: int) -> None:
        """Revert approval from executing back to approved if pre-flight locked."""
        from sqlalchemy import update

        session.execute(
            update(ApprovalRequest)
            .where(
                ApprovalRequest.id == approval_request_id,
                ApprovalRequest.status == "executing",
            )
            .values(status="approved")
        )
        session.commit()

