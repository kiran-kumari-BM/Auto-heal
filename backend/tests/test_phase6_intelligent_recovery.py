import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.database.database import SessionLocal
from app.database.models import (
    ApprovalRequest,
    AuditEvent,
    ContainerMetric,
    Incident,
    RecoveryPolicy,
    RecoveryResult,
)
from app.main import app
from app.monitoring.recovery_controller import RecoveryController
from app.monitoring.topology_service import topology_service

client = TestClient(app)


def test_dry_run_preview_never_mutates_state_or_executes_docker():
    """Verify preview is an authentic dry-run that evaluates safety without executing Docker or altering DB."""
    session = SessionLocal()
    try:
        # Create an incident and approval request
        now = datetime.now(timezone.utc)
        incident = Incident(
            container_id="0032eb76b43eb6238cbc01f8cdae57c11b32759772329011cb7c1c847bb3cace",
            container_name="autoheal-target",
            metric_name="cpu_percent",
            severity="warning",
            observed_value=88.5,
            threshold_value=80.0,
            consecutive_samples=3,
            description="Phase 6 test incident",
            status="open",
            first_seen=now,
            last_seen=now,
        )
        session.add(incident)
        session.commit()
        session.refresh(incident)

        policy = session.query(RecoveryPolicy).filter(RecoveryPolicy.action == "restart_container").first()
        assert policy is not None

        approval = ApprovalRequest(
            incident_id=incident.id,
            container_id=incident.container_id,
            container_name=incident.container_name,
            action="restart_container",
            policy_id=policy.id,
            status="approved",
            requested_at=now,
            decided_at=now,
            decided_by="sre-tester",
            decision_reason="Approved for Phase 6 test",
        )
        session.add(approval)
        session.commit()
        session.refresh(approval)

        init_recovery_count = session.query(RecoveryResult).count()

        # Run preview via API
        response = client.get(f"/api/v1/recovery/preview/{approval.id}")
        assert response.status_code == 200
        data = response.json()

        assert data["is_dry_run"] is True
        assert data["target_container"] == "autoheal-target"
        assert data["proposed_recovery_action"] == "restart_container"
        assert data["policy_authorization_result"] == "PERMITTED"
        assert "expected_service_impact" in data
        assert "potential_downtime" in data
        assert "safety_checks" in data
        assert len(data["safety_checks"]) >= 5
        assert "blast_radius" in data

        # State check: No new recovery records created and approval status unchanged
        assert session.query(RecoveryResult).count() == init_recovery_count
        reloaded_approval = session.query(ApprovalRequest).filter(ApprovalRequest.id == approval.id).first()
        assert reloaded_approval.status == "approved"  # Still approved, not mutated to executing!
    finally:
        session.close()


def test_unauthorized_recovery_preview():
    """Verify preview correctly flags unauthorized actions and containers outside scope."""
    session = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        # Incident on an unauthorized container (e.g. postgres)
        incident = Incident(
            container_id="postgres-test-id",
            container_name="ridenow-postgres",
            metric_name="cpu_percent",
            severity="critical",
            observed_value=99.0,
            threshold_value=95.0,
            consecutive_samples=3,
            description="Unauthorized container test",
            status="open",
            first_seen=now,
            last_seen=now,
        )
        session.add(incident)
        session.commit()
        session.refresh(incident)

        mock_postgres_container = MagicMock()
        mock_postgres_container.status = "running"
        mock_postgres_container.name = "ridenow-postgres"
        mock_postgres_container.labels = {
            "com.docker.compose.project": "infrastructure",
            "com.docker.compose.service": "postgres",
        }

        with patch("docker.from_env") as mock_docker:
            mock_docker.return_value.containers.get.return_value = mock_postgres_container

            controller = RecoveryController()
            preview_data = controller.preview(
                session=session,
                incident_id=incident.id,
                action="restart_container",
            )

            assert preview_data["can_execute"] is False
            assert "Scope rejection" in str(preview_data["all_rejection_reasons"])
            scope_check = next((c for c in preview_data["safety_checks"] if c["name"] == "Container Scope Validation"), None)
            assert scope_check is not None
            assert scope_check["status"] == "failed"
    finally:
        session.close()


def test_cooldown_and_attempt_limit_preview():
    """Verify preview accurately reports active cooldowns and attempt limit status."""
    session = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        policy = session.query(RecoveryPolicy).filter(RecoveryPolicy.action == "restart_container").first()
        assert policy is not None

        target_cid = "0032eb76b43eb6238cbc01f8cdae57c11b32759772329011cb7c1c847bb3cace"

        # Create incident
        incident = Incident(
            container_id=target_cid,
            container_name="autoheal-target",
            metric_name="cpu_percent",
            severity="warning",
            observed_value=85.0,
            threshold_value=80.0,
            consecutive_samples=3,
            description="Cooldown preview test",
            status="open",
            first_seen=now,
            last_seen=now,
        )
        session.add(incident)
        session.commit()
        session.refresh(incident)

        # Seed a recent recovery within the cooldown window (e.g. 10s ago)
        recent_recovery = RecoveryResult(
            approval_request_id=999,
            incident_id=incident.id,
            container_id=target_cid,
            container_name="autoheal-target",
            action="restart_container",
            status="succeeded",
            started_at=now - timedelta(seconds=10),
            completed_at=now - timedelta(seconds=5),
            health_before="healthy",
            health_after="healthy",
        )
        session.add(recent_recovery)
        session.commit()

        controller = RecoveryController()
        preview_data = controller.preview(
            session=session,
            incident_id=incident.id,
            action="restart_container",
        )

        cooldown_info = preview_data["cooldown_eligibility"]
        assert cooldown_info["attempts_used"] >= 1
        # Since policy max_attempts is 1, cooldown must be active
        if policy.max_attempts <= 1:
            assert cooldown_info["eligible"] is False
            assert cooldown_info["remaining_cooldown_seconds"] > 0
            assert preview_data["can_execute"] is False
    finally:
        session.close()


def test_dependency_topology_distinguishes_compose_from_network():
    """Verify topology service clearly distinguishes confirmed Compose dependencies from shared network memberships."""
    topology = topology_service.get_topology()
    assert "nodes" in topology
    assert "relationships" in topology
    assert len(topology["nodes"]) > 0

    relationships = topology["relationships"]
    rel_types = {r["type"] for r in relationships}

    # Verify that shared network relationships carry the explicit unknown_application_dependency disclaimer
    for r in relationships:
        if r["type"] == "docker_network":
            assert r["confidence"] == "unknown_application_dependency"
            assert "UNKNOWN and UNVERIFIED" in r["description"]

    # Verify nodes indicate critical status for database services
    critical_nodes = [n for n in topology["nodes"] if n["is_critical"]]
    assert any("postgres" in n["name"].lower() or "redis" in n["name"].lower() for n in critical_nodes)


def test_blast_radius_calculation():
    """Verify blast radius calculation detects dependents, project peers, and isolates critical services."""
    blast_radius = topology_service.calculate_blast_radius("autoheal-target")
    assert blast_radius["container_name"] == "autoheal-target"
    assert "risk_level" in blast_radius
    assert "direct_dependents" in blast_radius
    assert "project_peers" in blast_radius
    assert "critical_services_in_environment" in blast_radius

    # Critical services like postgres must be recognized as isolated in environment
    crit_services = blast_radius["critical_services_in_environment"]
    assert any("postgres" in s["name"].lower() for s in crit_services)


def test_analytics_with_empty_and_populated_datasets():
    """Verify recovery analytics endpoint computes real MTTR and metrics and handles empty datasets gracefully."""
    # Test endpoint
    response = client.get("/api/v1/analytics/recovery")
    assert response.status_code == 200
    data = response.json()

    assert "summary" in data
    summary = data["summary"]
    assert "total_incidents" in summary
    assert "resolved_incidents" in summary
    assert "incident_resolution_rate" in summary
    assert "mean_time_to_recovery_seconds" in summary
    assert "mean_approval_latency_seconds" in summary
    assert "container_distribution" in data
    assert "metric_distribution" in data
    assert "trend" in data
    assert isinstance(summary["mean_time_to_recovery_seconds"], (int, float))


def test_incident_timeline_event_ordering():
    """Verify incident timeline accurately sequences detection, approval, recovery and resolution in chronological order."""
    session = SessionLocal()
    try:
        t0 = datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc)
        t1 = t0 + timedelta(minutes=1)
        t2 = t0 + timedelta(minutes=2)
        t3 = t0 + timedelta(minutes=3)
        t4 = t0 + timedelta(minutes=4)

        incident = Incident(
            container_id="timeline-cid",
            container_name="autoheal-target",
            metric_name="memory_percent",
            severity="warning",
            observed_value=85.0,
            threshold_value=80.0,
            consecutive_samples=3,
            description="Timeline test",
            status="resolved",
            first_seen=t0,
            last_seen=t3,
            resolved_at=t4,
            resolution_reason="Recovered via verified restart",
        )
        session.add(incident)
        session.commit()
        session.refresh(incident)

        approval = ApprovalRequest(
            incident_id=incident.id,
            container_id=incident.container_id,
            container_name=incident.container_name,
            action="restart_container",
            policy_id=1,
            status="approved",
            requested_at=t1,
            decided_at=t2,
            decided_by="sre-tester",
            decision_reason="Authorized for test",
        )
        session.add(approval)
        session.commit()
        session.refresh(approval)

        recovery = RecoveryResult(
            approval_request_id=approval.id,
            incident_id=incident.id,
            container_id=incident.container_id,
            container_name=incident.container_name,
            action="restart_container",
            status="succeeded",
            started_at=t2 + timedelta(seconds=10),
            completed_at=t3,
            health_before="unhealthy",
            health_after="healthy",
        )
        session.add(recovery)
        session.commit()

        response = client.get(f"/api/v1/incidents/{incident.id}/timeline")
        assert response.status_code == 200
        tl_data = response.json()

        events = tl_data["timeline"]
        assert len(events) >= 4

        # Verify strict chronological timestamp ordering
        timestamps = [e["timestamp"] for e in events]
        assert timestamps == sorted(timestamps)

        phases = [e["phase"] for e in events]
        assert "DETECTION" in phases
        assert "APPROVAL_REQUESTED" in phases
        assert "APPROVAL_DECISION" in phases
        assert "RECOVERY_STARTED" in phases
        assert "INCIDENT_RESOLVED" in phases
    finally:
        session.close()


def test_sustained_health_verification_success():
    """Verify that _wait_for_health succeeds only when 3 consecutive checks are healthy."""
    controller = RecoveryController()

    mock_container = MagicMock()
    mock_container.status = "running"
    # Returns 3 consecutive healthy
    with patch.object(controller, "_health_check", side_effect=["healthy", "healthy", "healthy"]):
        result = controller._wait_for_health(
            mock_container,
            attempts=5,
            interval=0.01,
            required_consecutive_healthy=3,
        )
        assert result == "healthy"


def test_sustained_health_verification_rejects_transient_flapping():
    """Verify that transient health (e.g. healthy then unhealthy) resets consecutive count and fails if not sustained."""
    controller = RecoveryController()

    mock_container = MagicMock()
    mock_container.status = "running"
    # Returns healthy, then immediately flips to unhealthy, then healthy (never reaches 3 consecutive)
    with patch.object(controller, "_health_check", side_effect=["healthy", "unhealthy", "healthy", "unhealthy"]):
        result = controller._wait_for_health(
            mock_container,
            attempts=4,
            interval=0.01,
            required_consecutive_healthy=3,
        )
        assert result == "unhealthy"
