
from datetime import datetime, timedelta, timezone

from sqlalchemy import desc

from app.database.models import ContainerMetric, Incident
from app.adapters.docker.logs import DockerLogReader


def diagnose_incident(session, incident_id: int):
    """
    Diagnose an incident using:
    1. Historical CPU metrics
    2. Historical memory metrics
    3. Recent Docker container logs

    Returns evidence-based diagnostic findings.
    """

    # Step 1: Retrieve the incident.
    incident = (
        session.query(Incident)
        .filter(Incident.id == incident_id)
        .first()
    )

    if incident is None:
        return None

    # Step 2: Collect recent Docker logs.
    log_reader = None

    try:
        log_reader = DockerLogReader()

        log_result = log_reader.get_error_logs(
            incident.container_id,
            tail=100,
        )

    except Exception as exc:
        log_result = {
            "available": False,
            "error": str(exc),
            "lines_scanned": 0,
            "matching_lines": [],
        }

    finally:
        if log_reader:
            log_reader.close()

    # Step 3: Retrieve recent telemetry.
    cutoff = (
        datetime.now(timezone.utc) - timedelta(minutes=10)
    ).replace(tzinfo=None)

    samples = (
        session.query(ContainerMetric)
        .filter(
            ContainerMetric.container_id == incident.container_id,
            ContainerMetric.timestamp >= cutoff,
        )
        .order_by(desc(ContainerMetric.timestamp))
        .limit(10)
        .all()
    )

    # Step 4: Handle missing telemetry.
    if not samples:
        return {
            "incident_id": incident.id,
            "container_name": incident.container_name,
            "metric_name": incident.metric_name,
            "severity": incident.severity,
            "diagnosis": "Insufficient telemetry evidence",
            "confidence": "low",
            "evidence": [],
            "possible_causes": [],
            "log_evidence": log_result,
            "limitations": [
                "No recent telemetry samples were available.",
                "Container logs alone are insufficient to establish root cause.",
            ],
        }

    # Step 5: Analyze historical metrics.
    cpu_values = [
        sample.cpu_percent for sample in samples
    ]

    memory_values = [
        sample.memory_percent for sample in samples
    ]

    average_cpu = sum(cpu_values) / len(cpu_values)
    average_memory = sum(memory_values) / len(memory_values)

    latest_cpu = cpu_values[0]
    latest_memory = memory_values[0]

    # Step 6: Build evidence.
    evidence = [
        f"Analyzed {len(samples)} recent telemetry samples.",
        f"Average CPU usage: {average_cpu:.2f}%.",
        f"Latest CPU usage: {latest_cpu:.2f}%.",
        f"Average memory usage: {average_memory:.2f}%.",
        f"Latest memory usage: {latest_memory:.2f}%.",
        (
            f"Original incident: {incident.metric_name} "
            f"at {incident.observed_value:.2f}%."
        ),
    ]

    # Step 7: Evaluate Docker logs.
    if log_result["available"]:

        evidence.append(
            f"Scanned {log_result['lines_scanned']} container log lines."
        )

        if log_result["matching_lines"]:
            evidence.append(
                f"Found {len(log_result['matching_lines'])} "
                "potential error log messages."
            )
        else:
            evidence.append(
                "No matching error messages found in recent logs."
            )

    else:
        evidence.append(
            "Container logs were unavailable."
        )

    # Step 8: Determine possible causes.
    possible_causes = []

    if average_cpu >= 80 and average_memory >= 80:

        diagnosis = "Sustained CPU and memory pressure"

        possible_causes.extend([
            "The container may be experiencing simultaneous CPU and memory pressure.",
            "A workload increase or resource-intensive operation may be contributing.",
        ])

        confidence = "medium"

    elif average_cpu >= 80:

        diagnosis = "Sustained CPU pressure"

        possible_causes.extend([
            "A CPU-intensive workload may be consuming available processing capacity.",
            "An increase in request volume or background processing may be contributing.",
        ])

        confidence = "medium"

    elif average_memory >= 80:

        diagnosis = "Sustained memory pressure"

        possible_causes.extend([
            "The application may be retaining or allocating substantial memory.",
            "An increase in workload or memory-intensive processing may be contributing.",
        ])

        confidence = "medium"

    else:

        diagnosis = "Original resource anomaly is not currently sustained"

        possible_causes.append(
            "The earlier threshold breach may have been transient."
        )

        confidence = "low"

    # Step 9: Include log-related diagnostic evidence.
    log_matches = log_result.get("matching_lines", [])

    if log_matches:
        possible_causes.append(
            "Recent container logs contain messages matching "
            "error-related keywords. These messages require further investigation."
        )

    # Step 10: Return the complete diagnosis.
    return {
        "incident_id": incident.id,
        "container_name": incident.container_name,
        "metric_name": incident.metric_name,
        "severity": incident.severity,
        "diagnosis": diagnosis,
        "confidence": confidence,
        "evidence": evidence,
        "possible_causes": possible_causes,
        "log_evidence": log_result,
        "limitations": [
            "These are metric-based hypotheses, not confirmed root causes.",
            "Matching log keywords do not independently establish causation.",
            "Application traces, request rates, and dependency health "
            "have not yet been correlated.",
        ],
    }
