
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import desc

from app.database.database import SessionLocal
from app.database.models import ApprovalRequest, AuditEvent, Incident, RecoveryResult

router = APIRouter(
    prefix="/incidents",
    tags=["Incidents & Timeline"],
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


@router.get("/{incident_id}")
def get_incident(incident_id: int):
    """Retrieve full incident details."""
    session = SessionLocal()
    try:
        inc = session.query(Incident).filter(Incident.id == incident_id).first()
        if not inc:
            raise HTTPException(status_code=404, detail="Incident not found.")

        return {
            "id": inc.id,
            "container_id": inc.container_id,
            "container_name": inc.container_name,
            "metric_name": inc.metric_name,
            "severity": inc.severity,
            "observed_value": inc.observed_value,
            "threshold_value": inc.threshold_value,
            "consecutive_samples": inc.consecutive_samples,
            "description": inc.description,
            "status": inc.status,
            "first_seen": inc.first_seen.isoformat(),
            "last_seen": inc.last_seen.isoformat(),
            "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
            "resolution_reason": inc.resolution_reason,
        }
    finally:
        session.close()


@router.get("/{incident_id}/timeline")
def get_incident_timeline(incident_id: int):
    """
    Constructs an authentic, chronological event timeline for a specific incident using
    persisted Incident, ApprovalRequest, RecoveryResult, and AuditEvent records.
    Never invents missing lifecycle events.
    """
    session = SessionLocal()
    try:
        incident = session.query(Incident).filter(Incident.id == incident_id).first()
        if not incident:
            raise HTTPException(status_code=404, detail="Incident not found.")

        approvals = (
            session.query(ApprovalRequest)
            .filter(ApprovalRequest.incident_id == incident_id)
            .order_by(ApprovalRequest.requested_at)
            .all()
        )

        recoveries = (
            session.query(RecoveryResult)
            .filter(RecoveryResult.incident_id == incident_id)
            .order_by(RecoveryResult.started_at)
            .all()
        )

        audit_events = (
            session.query(AuditEvent)
            .filter(
                (AuditEvent.resource_id == str(incident_id))
                | (AuditEvent.resource_id == incident.container_name)
                | (AuditEvent.resource_id == incident.container_id)
            )
            .all()
        )

        timeline: List[Dict[str, Any]] = []

        # 1. Incident Creation / Detection
        t_detect = incident.first_seen
        if t_detect.tzinfo is None:
            t_detect = t_detect.replace(tzinfo=timezone.utc)

        timeline.append({
            "phase": "DETECTION",
            "event_type": "incident_detected",
            "timestamp": t_detect.isoformat(),
            "actor": "autoheal-detector",
            "title": f"Anomaly Detected: {incident.metric_name}",
            "description": (
                f"Consecutive threshold breach confirmed ({incident.observed_value:.2f}% vs "
                f"{incident.threshold_value:.2f}% limit). Incident #{incident.id} opened."
            ),
            "severity": incident.severity,
        })

        # 2. Approvals
        for app in approvals:
            t_req = app.requested_at
            if t_req.tzinfo is None:
                t_req = t_req.replace(tzinfo=timezone.utc)

            timeline.append({
                "phase": "APPROVAL_REQUESTED",
                "event_type": "approval_requested",
                "timestamp": t_req.isoformat(),
                "actor": "autoheal-policy-engine",
                "title": f"Approval Requested: #{app.id}",
                "description": f"Proposed recovery action '{app.action}' submitted for human SRE authorization.",
                "approval_id": app.id,
                "action": app.action,
            })

            if app.decided_at:
                t_dec = app.decided_at
                if t_dec.tzinfo is None:
                    t_dec = t_dec.replace(tzinfo=timezone.utc)

                timeline.append({
                    "phase": "APPROVAL_DECISION",
                    "event_type": f"approval_{app.status}",
                    "timestamp": t_dec.isoformat(),
                    "actor": app.decided_by or "local-operator",
                    "title": f"Approval #{app.id} {app.status.upper()}",
                    "description": f"Decision: {app.status}. Reason: {app.decision_reason or 'No reason provided.'}",
                    "approval_id": app.id,
                    "status": app.status,
                })

        # 3. Recoveries
        for rec in recoveries:
            t_start = rec.started_at
            if t_start.tzinfo is None:
                t_start = t_start.replace(tzinfo=timezone.utc)

            timeline.append({
                "phase": "RECOVERY_STARTED",
                "event_type": "recovery_started",
                "timestamp": t_start.isoformat(),
                "actor": "autoheal-recovery-controller",
                "title": f"Recovery Execution Initiated (#{rec.id})",
                "description": (
                    f"Action '{rec.action}' executed. Container lock acquired. "
                    f"Health before recovery: {rec.health_before or 'unknown'}."
                ),
                "recovery_id": rec.id,
                "action": rec.action,
            })

            if rec.completed_at:
                t_end = rec.completed_at
                if t_end.tzinfo is None:
                    t_end = t_end.replace(tzinfo=timezone.utc)

                status_upper = rec.status.upper()
                desc_text = f"Recovery {rec.status}. Health verified after restart: {rec.health_after}."
                if rec.error_message:
                    desc_text += f" Error: {rec.error_message}"

                timeline.append({
                    "phase": "RECOVERY_COMPLETED",
                    "event_type": f"recovery_{rec.status}",
                    "timestamp": t_end.isoformat(),
                    "actor": "autoheal-recovery-controller",
                    "title": f"Recovery Execution {status_upper}",
                    "description": desc_text,
                    "recovery_id": rec.id,
                    "status": rec.status,
                })

        # 4. Relevant Audit Events (e.g. root cause diagnosis, rejection)
        for ev in audit_events:
            t_ev = ev.timestamp
            if t_ev.tzinfo is None:
                t_ev = t_ev.replace(tzinfo=timezone.utc)

            # Avoid duplicating approvals/recoveries already added
            if ev.event_type in ("diagnosis_synthesized", "recovery_rejected", "recovery_preflight_passed"):
                details_obj = {}
                try:
                    details_obj = json.loads(ev.details) if isinstance(ev.details, str) else ev.details
                except Exception:
                    pass

                timeline.append({
                    "phase": "AUDIT_EVENT",
                    "event_type": ev.event_type,
                    "timestamp": t_ev.isoformat(),
                    "actor": ev.actor,
                    "title": ev.event_type.replace("_", " ").title(),
                    "description": details_obj.get("reason") or details_obj.get("summary") or ev.details[:200],
                })

        # 5. Incident Resolution
        if incident.status == "resolved" and incident.resolved_at:
            t_res = incident.resolved_at
            if t_res.tzinfo is None:
                t_res = t_res.replace(tzinfo=timezone.utc)

            timeline.append({
                "phase": "INCIDENT_RESOLVED",
                "event_type": "incident_resolved",
                "timestamp": t_res.isoformat(),
                "actor": "autoheal-detector",
                "title": f"Incident #{incident.id} Resolved",
                "description": incident.resolution_reason or "Metrics confirmed healthy across consecutive sampling cycles.",
            })

        # Sort all timeline events strictly chronologically
        timeline.sort(key=lambda x: x["timestamp"])

        return {
            "incident_id": incident.id,
            "container_name": incident.container_name,
            "status": incident.status,
            "event_count": len(timeline),
            "timeline": timeline,
        }

    finally:
        session.close()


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
