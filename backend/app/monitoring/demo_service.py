import json
import logging
import os
import subprocess
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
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
    the dedicated autoheal-target container with complete lifecycle management.
    """

    def __init__(self):
        self.active_scenario: Optional[str] = None
        self.scenario_status: str = "IDLE"  # "IDLE", "RUNNING", "COMPLETED", "FAILED"
        self.scenario_started_at: Optional[datetime] = None
        self.scenario_duration_seconds: int = 0
        self.last_completed_scenario: Optional[str] = None

    def list_scenarios(self) -> List[Dict[str, Any]]:
        return DEMO_SCENARIOS

    def is_stress_process_running(self, container) -> bool:
        """Inspect container process table to verify whether a stress workload is actively running."""
        try:
            top_data = container.top()
            processes = top_data.get("Processes", [])
            titles = top_data.get("Titles", [])
            cmd_idx = titles.index("CMD") if "CMD" in titles else -1

            for proc in processes:
                cmd = proc[cmd_idx] if cmd_idx != -1 and cmd_idx < len(proc) else (proc[-1] if proc else "")
                # Any non-uvicorn process running python or bytearray stress code
                if "uvicorn" not in cmd and any(marker in cmd for marker in ("python", "bytearray", "stress", "iter(")):
                    return True
            return False
        except Exception as exc:
            logger.debug("Could not inspect processes in %s: %s", TARGET_CONTAINER_NAME, exc)
            return False

    def check_application_health(self) -> Tuple[str, Dict[str, Any]]:
        """Query HTTP health endpoint exclusively on autoheal-target port 8001."""
        try:
            url = f"http://127.0.0.1:{TARGET_PORT}/health"
            req = Request(url, headers={"User-Agent": "AutoHeal-Demo-Monitor"})
            with urlopen(req, timeout=2) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("status", "unknown"), data
        except Exception as exc:
            return "unhealthy", {"error": str(exc)}

    def _cleanup_target_environment(self, container=None) -> bool:
        """
        Clean up ONLY the dedicated autoheal-target container.
        Never touches RideNow Redis, PostgreSQL, or other infrastructure.
        """
        # 1. Remove demo recovery failure flag
        if os.path.exists(DEMO_FAILURE_FLAG_PATH):
            try:
                os.remove(DEMO_FAILURE_FLAG_PATH)
            except OSError:
                pass

        # 2. Reset in-memory simulation in autoheal-target via HTTP POST /reset
        try:
            url = f"http://127.0.0.1:{TARGET_PORT}/reset"
            req = Request(url, data=b"", headers={"User-Agent": "AutoHeal-Demo-Service"}, method="POST")
            with urlopen(req, timeout=3) as resp:
                pass
        except Exception as exc:
            logger.debug("Could not call /reset on autoheal-target: %s", exc)

        # 3. Terminate any lingering Python exec stress loops inside autoheal-target
        try:
            if not container:
                client = docker.from_env()
                container = client.containers.get(TARGET_CONTAINER_NAME)
            if container and container.status == "running":
                kill_cmd = (
                    "python3 -c \"import psutil; [p.kill() for p in psutil.process_iter() "
                    "if p.pid != 1 and 'uvicorn' not in ' '.join(p.cmdline()) and 'python' in p.name()]\""
                )
                container.exec_run(kill_cmd)
        except Exception as exc:
            logger.debug("Could not kill lingering stress processes in %s: %s", TARGET_CONTAINER_NAME, exc)

        # 4. Verify application health after cleanup
        health, _ = self.check_application_health()
        return health == "healthy"

    def reconcile_lifecycle(self, container=None) -> Dict[str, Any]:
        """
        Reconcile scenario lifecycle:
        - Check elapsed duration vs configured duration.
        - Verify actual physical workload state inside autoheal-target (do not rely solely on time).
        - Transition RUNNING -> COMPLETED when duration has elapsed and workload is no longer running.
        """
        now = datetime.now(timezone.utc)

        if self.scenario_status == "RUNNING" and self.active_scenario and self.scenario_started_at:
            elapsed = (now - self.scenario_started_at).total_seconds()
            remaining = max(0, int(self.scenario_duration_seconds - elapsed))

            # Determine if physical workload is still actively running in container
            workload_active = False
            if container:
                if self.active_scenario in ("high_cpu", "high_memory"):
                    workload_active = self.is_stress_process_running(container)
                elif self.active_scenario == "app_health_failure":
                    health, _ = self.check_application_health()
                    workload_active = (health == "unhealthy")
                elif self.active_scenario == "recovery_failure":
                    workload_active = os.path.exists(DEMO_FAILURE_FLAG_PATH)

            # Scenario duration has elapsed
            if elapsed >= self.scenario_duration_seconds:
                # If workload is still running, check if it's an endpoint simulation that should be auto-cleared
                if self.active_scenario in ("app_health_failure", "recovery_failure"):
                    self._cleanup_target_environment(container)
                    workload_active = False

                if not workload_active:
                    self.scenario_status = "COMPLETED"
                    self.last_completed_scenario = self.active_scenario
                    self.active_scenario = None
                    return {
                        "scenario_status": "COMPLETED",
                        "remaining_seconds": 0,
                        "workload_running": False,
                    }
                else:
                    # Duration expired but stress process is still finishing
                    return {
                        "scenario_status": "RUNNING",
                        "remaining_seconds": 0,
                        "workload_running": True,
                    }
            else:
                return {
                    "scenario_status": "RUNNING",
                    "remaining_seconds": remaining,
                    "workload_running": workload_active,
                }

        return {
            "scenario_status": self.scenario_status,
            "remaining_seconds": 0,
            "workload_running": False,
        }

    def get_status(self, session) -> Dict[str, Any]:
        """Query real container health, latest telemetry, and incident state with reconciled lifecycle."""
        container_online = False
        container_id = None
        container_state = "offline"
        container = None

        # Check Docker container state
        try:
            client = docker.from_env()
            container = client.containers.get(TARGET_CONTAINER_NAME)
            container_online = container.status == "running"
            container_id = container.id
            container_state = container.status
        except Exception:
            pass

        # Reconcile scenario lifecycle before building response
        lifecycle = self.reconcile_lifecycle(container)

        # Check HTTP health endpoint on port 8001
        app_health = "unreachable"
        app_details = {}
        if container_online:
            app_health, app_details = self.check_application_health()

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
            "scenario_status": lifecycle["scenario_status"],
            "scenario_started_at": self.scenario_started_at.isoformat() if self.scenario_started_at else None,
            "scenario_duration_seconds": self.scenario_duration_seconds,
            "scenario_remaining_seconds": lifecycle["remaining_seconds"],
            "workload_running": lifecycle["workload_running"],
            "last_completed_scenario": self.last_completed_scenario,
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
        """
        Trigger an isolated, bounded fault scenario exclusively on autoheal-target.
        Enforces scenario isolation, prevents overlapping executions, and cleans up baseline.
        """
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

        # Check for scenario overlap: Prevent starting if another scenario is still RUNNING
        lifecycle = self.reconcile_lifecycle(container)
        if lifecycle["scenario_status"] == "RUNNING" and self.active_scenario:
            raise ValueError(
                f"Cannot start scenario: '{self.active_scenario}' is currently RUNNING with "
                f"{lifecycle['remaining_seconds']}s remaining. Wait for completion or click Reset."
            )

        # Enforce Scenario Isolation: Clean up only autoheal-target environment before launching
        self._cleanup_target_environment(container)

        now = datetime.now(timezone.utc)
        duration = scenario.get("duration_seconds", 45)

        self.active_scenario = scenario_id
        self.scenario_status = "RUNNING"
        self.scenario_started_at = now
        self.scenario_duration_seconds = duration

        try:
            if scenario_id == "high_cpu":
                # Run a bounded CPU stress process inside autoheal-target for 35s
                cmd = (
                    f"python3 -c \"import time; end=time.time()+{duration}; "
                    "v=0; [None for _ in iter(lambda: time.time() > end, True) if not [None for _ in range(10000)]]\""
                )
                container.exec_run(cmd, detach=True)
                logger.info("Started bounded CPU workload inside %s for %ds", TARGET_CONTAINER_NAME, duration)

            elif scenario_id == "high_memory":
                # Allocate 420 MB bytearray inside autoheal-target for 45s
                cmd = (
                    f"python3 -c \"import time; buf=bytearray(420 * 1024 * 1024); "
                    f"time.sleep({duration})\""
                )
                container.exec_run(cmd, detach=True)
                logger.info("Allocated 420MB memory buffer inside %s for %ds", TARGET_CONTAINER_NAME, duration)

            elif scenario_id == "app_health_failure":
                # Call /simulate/unhealthy endpoint on port 8001
                url = f"http://127.0.0.1:{TARGET_PORT}/simulate/unhealthy"
                req = Request(url, data=b"", headers={"User-Agent": "AutoHeal-Demo-Service"}, method="POST")
                with urlopen(req, timeout=3) as resp:
                    pass

            elif scenario_id == "recovery_failure":
                # Set persistent demo failure flag
                with open(DEMO_FAILURE_FLAG_PATH, "w") as f:
                    f.write(f"simulated_recovery_failure at {now.isoformat()}\n")

        except Exception as exc:
            self.scenario_status = "FAILED"
            self.active_scenario = None
            logger.error("Failed to start scenario %s: %s", scenario_id, exc)
            raise RuntimeError(f"Workload execution failed: {exc}")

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
                    "duration_seconds": duration,
                }),
                timestamp=now,
            )
        )
        session.commit()

        return {
            "status": "started",
            "scenario": scenario,
            "scenario_status": "RUNNING",
            "scenario_duration_seconds": duration,
            "scenario_remaining_seconds": duration,
            "started_at": now.isoformat(),
            "target": TARGET_CONTAINER_NAME,
        }

    def reset(self, session) -> Dict[str, Any]:
        """
        Reset all active demonstration scenarios and simulations exclusively on autoheal-target.
        Restores target container and dashboard to a healthy baseline.
        """
        self.active_scenario = None
        self.scenario_status = "IDLE"
        self.scenario_started_at = None
        self.scenario_duration_seconds = 0

        # Perform complete environment cleanup on autoheal-target
        client = None
        container = None
        try:
            client = docker.from_env()
            container = client.containers.get(TARGET_CONTAINER_NAME)
        except Exception:
            pass

        restored_healthy = self._cleanup_target_environment(container)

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
                    "restored_healthy": restored_healthy,
                }),
                timestamp=now,
            )
        )
        session.commit()

        return {
            "status": "reset",
            "scenario_status": "IDLE",
            "application_health": "healthy" if restored_healthy else "unhealthy",
            "message": f"Demonstration state reset for {TARGET_CONTAINER_NAME}.",
            "timestamp": now.isoformat(),
        }


demo_service = DemoService()
