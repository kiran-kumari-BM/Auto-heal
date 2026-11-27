import json
import logging
import os
import subprocess
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen

import docker

from app.database.models import ApprovalRequest, AuditEvent, ContainerMetric, Incident, RecoveryResult

logger = logging.getLogger("autoheal.demo")

TARGET_CONTAINER_NAME = "autoheal-target"
TARGET_PORT = 8001
DEMO_FAILURE_FLAG_PATH = "/tmp/autoheal_demo_recovery_failure.flag"

DEMO_SCENARIOS = [
    {
        "id": "high_cpu",
        "name": "High CPU Utilization",
        "type": "resource_stress",
        "metric": "cpu_percent",
        "target": "autoheal-target",
        "description": "Executes a bounded CPU workload inside autoheal-target for 35 seconds. Real CPU usage will spike > 85%, triggering CPU anomaly detection after 3 consecutive samples.",
        "duration_seconds": 35,
        "expected_severity": "warning",
    },
    {
        "id": "high_memory",
        "name": "High Memory Utilization",
        "type": "resource_stress",
        "metric": "memory_percent",
        "target": "autoheal-target",
        "description": "Allocates 420 MB in RAM inside autoheal-target (exceeding 80% of its 512 MB cgroup limit). Generates genuine memory pressure to trigger memory anomaly detection.",
        "duration_seconds": 45,
        "expected_severity": "warning",
    },
    {
        "id": "app_health_failure",
        "name": "Application Health Failure",
        "type": "endpoint_failure",
        "metric": "http_status",
        "target": "autoheal-target",
        "description": "Forces autoheal-target into an unhealthy application state via /simulate/unhealthy. Causes /health to return status 'unhealthy' and /business to return HTTP 503.",
        "duration_seconds": 60,
        "expected_severity": "critical",
    },
    {
        "id": "recovery_failure",
        "name": "Simulated Recovery Failure & Safeguards",
        "type": "safeguard_test",
        "metric": "post_recovery_health",
        "target": "autoheal-target",
        "description": "Simulates a persistent container failure during recovery. Verifies that the approval transitions to 'failed', the incident remains open, failure is persisted to RecoveryResult and AuditEvent, and cooldown is enforced.",
        "duration_seconds": 60,
        "expected_severity": "critical",
    },
]


class DemoService:
    """
    Manages safe, bounded, isolated demonstration scenarios exclusively on
    the dedicated autoheal-target container.
    """

    def __init__(self):
        self.active_scenario: Optional[str] = None
        self.active_scenario_start: Optional[datetime] = None

    def list_scenarios(self) -> List[Dict[str, Any]]:
        return DEMO_SCENARIOS

    def get_status(self, session) -> Dict[str, Any]:
        """Query real container health, latest telemetry, and incident state."""
        container_online = False
        container_id = None
        container_state = "offline"

        # Check Docker container state
        try:
            client = docker.from_env()
            container = client.containers.get(TARGET_CONTAINER_NAME)
            container_online = container.status == "running"
            container_id = container.id
            container_state = container.status
        except Exception:
            pass

        # Check HTTP health endpoint on port 8001
        app_health = "unreachable"
        app_details = {}
        if container_online:
            try:
                url = f"http://127.0.0.1:{TARGET_PORT}/health"
                req = Request(url, headers={"User-Agent": "AutoHeal-Demo-Monitor"})
                with urlopen(req, timeout=2) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    app_health = data.get("status", "unknown")
                    app_details = data
            except Exception as exc:
                app_health = "unhealthy"
                app_details = {"error": str(exc)}

        # Query latest metric for autoheal-target
        latest_metric = (
            session.query(ContainerMetric)
            .filter(ContainerMetric.container_name == TARGET_CONTAINER_NAME)
            .order_by(ContainerMetric.timestamp.desc())
            .first()
        )

        # Query active open incidents for autoheal-target
        open_incident = (
            session.query(Incident)
            .filter(
                Incident.container_name == TARGET_CONTAINER_NAME,
                Incident.status == "open",
            )
            .order_by(Incident.id.desc())
            .first()
        )

        # Query active approval request for autoheal-target
        active_approval = (
            session.query(ApprovalRequest)
            .filter(
                ApprovalRequest.container_name == TARGET_CONTAINER_NAME,
                ApprovalRequest.status.in_(["pending", "approved", "executing"]),
            )
            .order_by(ApprovalRequest.id.desc())
            .first()
        )

        # Query latest recovery result
        latest_recovery = (
            session.query(RecoveryResult)
            .filter(RecoveryResult.container_name == TARGET_CONTAINER_NAME)
            .order_by(RecoveryResult.id.desc())
            .first()
        )

        recovery_failure_simulated = os.path.exists(DEMO_FAILURE_FLAG_PATH)

        return {
            "target_container": TARGET_CONTAINER_NAME,
            "container_id": container_id[:12] if container_id else None,
            "container_state": container_state,
            "container_online": container_online,
            "application_health": app_health,
            "application_details": app_details,
            "active_scenario": self.active_scenario,
            "recovery_failure_simulated": recovery_failure_simulated,
            "latest_telemetry": {
                "cpu_percent": latest_metric.cpu_percent if latest_metric else 0.0,
                "memory_percent": latest_metric.memory_percent if latest_metric else 0.0,
                "uptime_seconds": latest_metric.uptime_seconds if latest_metric else 0.0,
                "timestamp": latest_metric.timestamp.isoformat() if latest_metric else None,
            }
            if latest_metric
            else None,
            "active_incident": {
                "id": open_incident.id,
                "metric_name": open_incident.metric_name,
                "severity": open_incident.severity,
                "observed_value": open_incident.observed_value,
                "threshold_value": open_incident.threshold_value,
                "consecutive_samples": open_incident.consecutive_samples,
                "status": open_incident.status,
            }
            if open_incident
            else None,
            "active_approval": {
                "id": active_approval.id,
                "incident_id": active_approval.incident_id,
                "status": active_approval.status,
                "action": active_approval.action,
            }
            if active_approval
            else None,
            "latest_recovery": {
                "id": latest_recovery.id,
                "status": latest_recovery.status,
                "health_before": latest_recovery.health_before,
                "health_after": latest_recovery.health_after,
            }
            if latest_recovery
            else None,
        }

    def start_scenario(self, session, scenario_id: str) -> Dict[str, Any]:
        """Trigger an isolated, bounded fault scenario exclusively on autoheal-target."""
        scenario = next((s for s in DEMO_SCENARIOS if s["id"] == scenario_id), None)
        if not scenario:
            raise ValueError(f"Unknown demonstration scenario: {scenario_id}")

        client = docker.from_env()
        try:
            container = client.containers.get(TARGET_CONTAINER_NAME)
            if container.status != "running":
                raise ValueError(f"Target container {TARGET_CONTAINER_NAME} is not running.")
        except Exception as exc:
            raise ValueError(f"Cannot access target container: {exc}")

        now = datetime.now(timezone.utc)
        self.active_scenario = scenario_id
        self.active_scenario_start = now

        if scenario_id == "high_cpu":
            # Run a bounded CPU stress process inside autoheal-target for 35s
            duration = scenario.get("duration_seconds", 35)
            cmd = (
                f"python3 -c \"import time; end=time.time()+{duration}; "
                "v=0; [None for _ in iter(lambda: time.time() > end, True) if not [None for _ in range(10000)]]\""
            )
            container.exec_run(cmd, detach=True)
            logger.info("Started bounded CPU workload inside %s for %ds", TARGET_CONTAINER_NAME, duration)

        elif scenario_id == "high_memory":
            # Allocate 420 MB bytearray inside autoheal-target for 45s
            duration = scenario.get("duration_seconds", 45)
            cmd = (
                f"python3 -c \"import time; buf=bytearray(420 * 1024 * 1024); "
                f"time.sleep({duration})\""
            )
            container.exec_run(cmd, detach=True)
            logger.info("Allocated 420MB memory buffer inside %s for %ds", TARGET_CONTAINER_NAME, duration)

        elif scenario_id == "app_health_failure":
            # Call /simulate/unhealthy endpoint on port 8001
            try:
                url = f"http://127.0.0.1:{TARGET_PORT}/simulate/unhealthy"
                req = Request(url, data=b"", headers={"User-Agent": "AutoHeal-Demo-Service"}, method="POST")
                with urlopen(req, timeout=3) as resp:
                    pass
            except Exception as exc:
                logger.warning("Error invoking /simulate/unhealthy: %s", exc)

        elif scenario_id == "recovery_failure":
            # Touch persistent demo failure flag
            try:
                with open(DEMO_FAILURE_FLAG_PATH, "w") as f:
                    f.write(f"simulated_recovery_failure at {now.isoformat()}\n")
            except Exception as exc:
                logger.error("Failed to set demo failure flag: %s", exc)

        # Audit event recording
        session.add(
            AuditEvent(
                event_type="demo_scenario_started",
                resource_type="container",
                resource_id=TARGET_CONTAINER_NAME,
                actor="SRE-Demo-Operator",
                details=json.dumps({
                    "scenario_id": scenario_id,
                    "scenario_name": scenario["name"],
                    "description": scenario["description"],
                    "target": TARGET_CONTAINER_NAME,
                }),
                timestamp=now,
            )
        )
        session.commit()

        return {
            "status": "started",
            "scenario": scenario,
            "started_at": now.isoformat(),
            "target": TARGET_CONTAINER_NAME,
        }

    def reset(self, session) -> Dict[str, Any]:
        """Reset all active demonstration scenarios and simulations on autoheal-target."""
        self.active_scenario = None
        self.active_scenario_start = None

        # Remove recovery failure simulation flag
        if os.path.exists(DEMO_FAILURE_FLAG_PATH):
            try:
                os.remove(DEMO_FAILURE_FLAG_PATH)
            except OSError:
                pass

        # Reset in-memory simulation in autoheal-target via HTTP
        try:
            url = f"http://127.0.0.1:{TARGET_PORT}/reset"
            req = Request(url, data=b"", headers={"User-Agent": "AutoHeal-Demo-Service"}, method="POST")
            with urlopen(req, timeout=3) as resp:
                pass
        except Exception:
            pass

        # Kill any lingering Python exec stress loops inside autoheal-target
        try:
            client = docker.from_env()
            container = client.containers.get(TARGET_CONTAINER_NAME)
            kill_cmd = (
                "python3 -c \"import psutil, os; [p.kill() for p in psutil.process_iter() "
                "if p.pid != 1 and 'python3' in p.name()]\""
            )
            container.exec_run(kill_cmd)
        except Exception:
            pass

        now = datetime.now(timezone.utc)
        session.add(
            AuditEvent(
                event_type="demo_scenario_reset",
                resource_type="container",
                resource_id=TARGET_CONTAINER_NAME,
                actor="SRE-Demo-Operator",
                details=json.dumps({
                    "message": "All demonstration scenarios and fault injections reset.",
                    "target": TARGET_CONTAINER_NAME,
                }),
                timestamp=now,
            )
        )
        session.commit()

        return {
            "status": "reset",
            "message": f"Demonstration state reset for {TARGET_CONTAINER_NAME}.",
            "timestamp": now.isoformat(),
        }


demo_service = DemoService()
