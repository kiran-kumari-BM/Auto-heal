
import json
from datetime import datetime, timezone

from sqlalchemy import desc

from app.database.models import AuditEvent, ContainerMetric, Incident
from app.monitoring.config import (
    CONSECUTIVE_HEALTHY_SAMPLES,
    CONSECUTIVE_SAMPLES,
    CPU_CRITICAL_THRESHOLD,
    CPU_WARNING_THRESHOLD,
    MEMORY_CRITICAL_THRESHOLD,
    MEMORY_WARNING_THRESHOLD,
)


def evaluate_metric(
    session,
    container_id: str,
    container_name: str,
    metric_name: str,
    current_value: float,
    warning_threshold: float,
    critical_threshold: float,
):
    """
    Evaluate recent samples and manage incident lifecycle:
    - Creates or updates an open incident on consecutive abnormal samples.
    - Resolves an existing open incident only after consecutive healthy samples.
    - Preserves historical records and logs audit events.
    """
    now = datetime.now(timezone.utc)

    # 1. Query recent samples for this container
    max_samples = max(CONSECUTIVE_SAMPLES, CONSECUTIVE_HEALTHY_SAMPLES)
    recent_samples = (
        session.query(ContainerMetric)
        .filter(ContainerMetric.container_id == container_id)
        .order_by(desc(ContainerMetric.timestamp))
        .limit(max_samples)
        .all()
    )

    existing_open = (
        session.query(Incident)
        .filter(
            Incident.container_id == container_id,
            Incident.metric_name == metric_name,
            Incident.status == "open",
        )
        .first()
    )

    if not recent_samples:
        return None

    # Check for anomaly threshold violation (consecutive abnormal samples)
    if len(recent_samples) >= CONSECUTIVE_SAMPLES:
        anomaly_values = [
            getattr(sample, metric_name)
            for sample in recent_samples[:CONSECUTIVE_SAMPLES]
        ]

        if all(v >= warning_threshold for v in anomaly_values):
            severity = (
                "critical"
                if all(v >= critical_threshold for v in anomaly_values)
                else "warning"
            )

            description = (
                f"{container_name} has sustained high {metric_name}: "
                f"{current_value:.2f}% across "
                f"{CONSECUTIVE_SAMPLES} consecutive samples."
            )

            if existing_open:
                existing_open.observed_value = current_value
                existing_open.severity = severity
                existing_open.consecutive_samples = CONSECUTIVE_SAMPLES
                existing_open.last_seen = now
                existing_open.description = description
                existing_open.threshold_value = (
                    critical_threshold
                    if severity == "critical"
                    else warning_threshold
                )
                return existing_open

            # Create new incident
            incident = Incident(
                container_id=container_id,
                container_name=container_name,
                metric_name=metric_name,
                severity=severity,
                observed_value=current_value,
                threshold_value=(
                    critical_threshold
                    if severity == "critical"
                    else warning_threshold
                ),
                consecutive_samples=CONSECUTIVE_SAMPLES,
                description=description,
                status="open",
                first_seen=now,
                last_seen=now,
            )
            session.add(incident)
            session.flush()

            session.add(
                AuditEvent(
                    event_type="incident_created",
                    resource_type="incident",
                    resource_id=str(incident.id),
                    actor="autoheal-detector",
                    details=json.dumps({
                        "container_name": container_name,
                        "metric_name": metric_name,
                        "severity": severity,
                        "observed_value": current_value,
                    }),
                    timestamp=now,
                )
            )
            return incident

    # 2. Check for incident resolution (consecutive healthy samples)
    if existing_open and len(recent_samples) >= CONSECUTIVE_HEALTHY_SAMPLES:
        healthy_values = [
            getattr(sample, metric_name)
            for sample in recent_samples[:CONSECUTIVE_HEALTHY_SAMPLES]
        ]

        if all(v < warning_threshold for v in healthy_values):
            reason = (
                f"Metric returned to normal: {current_value:.2f}% across "
                f"{CONSECUTIVE_HEALTHY_SAMPLES} consecutive healthy samples."
            )
            existing_open.status = "resolved"
            existing_open.resolved_at = now
            existing_open.resolution_reason = reason
            existing_open.last_seen = now

            session.add(
                AuditEvent(
                    event_type="incident_resolved",
                    resource_type="incident",
                    resource_id=str(existing_open.id),
                    actor="autoheal-detector",
                    details=json.dumps({
                        "incident_id": existing_open.id,
                        "container_name": container_name,
                        "metric_name": metric_name,
                        "reason": reason,
                        "current_value": current_value,
                    }),
                    timestamp=now,
                )
            )
            session.flush()
            return existing_open

    return None


def detect_anomalies(session, records: list[dict]):
    """Evaluate CPU and memory for each successfully collected container."""
    detected = []

    for record in records:
        if "error" in record:
            continue

        checks = [
            (
                "cpu_percent",
                record["cpu_percent"],
                CPU_WARNING_THRESHOLD,
                CPU_CRITICAL_THRESHOLD,
            ),
            (
                "memory_percent",
                record["memory_percent"],
                MEMORY_WARNING_THRESHOLD,
                MEMORY_CRITICAL_THRESHOLD,
            ),
        ]

        for metric_name, value, warning, critical in checks:
            incident = evaluate_metric(
                session=session,
                container_id=record["container_id"],
                container_name=record["container_name"],
                metric_name=metric_name,
                current_value=value,
                warning_threshold=warning,
                critical_threshold=critical,
            )

            if incident:
                detected.append(incident)

    return detected
