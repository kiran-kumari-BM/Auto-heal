import os
import tempfile
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.database import Base, run_migrations
from app.database.models import (
    ApprovalRequest,
    AuditEvent,
    ContainerMetric,
    Incident,
    RecoveryPolicy,
    RecoveryResult,
)
from app.monitoring.detector import detect_anomalies
from app.monitoring.diagnosis import diagnose_incident
from app.monitoring.recovery_controller import RecoveryController


@pytest.fixture
def isolated_db():
    """Create an isolated temporary SQLite database for Phase 4 E2E testing."""
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_phase4_e2e.db")
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(bind=engine)
    run_migrations(engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )
    session = TestingSessionLocal()

    # Pre-seed default recovery policy for target
    policy = RecoveryPolicy(
        policy_name="autoheal-target-restart",
        action="restart_container",
        target_label="com.docker.compose.service=target-service",
        enabled=True,
        requires_approval=True,
        max_attempts=3,
        cooldown_seconds=300,
    )
    session.add(policy)
    session.commit()

    try:
        yield session, TestingSessionLocal, policy
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except OSError:
                pass


def test_complete_recovery_lifecycle_end_to_end(isolated_db):
    """
    Validates complete lifecycle:
    Incident detected
    -> Diagnosis
    -> Recovery approval requested
    -> Operator approves
    -> Operator explicitly executes
    -> Atomic execution claim
    -> Container lock acquired
    -> Policy & cooldown validation
    -> Mocked Docker recovery
    -> Application health verification
    -> Recovery result persisted
    -> Audit event persisted
    -> Incident auto-resolved on subsequent healthy telemetry.
    """
    session, SessionFactory, policy = isolated_db
    container_id = "test-target-container-001"
    container_name = "autoheal-target"
    now = datetime.now(timezone.utc)

    # Step 1: Detect Anomaly (3 consecutive abnormal samples)
    for i in range(3):
        m = ContainerMetric(
            container_id=container_id,
            container_name=container_name,
            timestamp=now - timedelta(seconds=(3 - i) * 10),
            cpu_percent=88.5,
            memory_usage_bytes=100 * 1024 * 1024,
            memory_limit_bytes=512 * 1024 * 1024,
            memory_percent=19.5,
            network_rx_bytes=1000,
            network_tx_bytes=1000,
            disk_read_bytes=1000,
            disk_write_bytes=1000,
            network_rx_bps=0.0,
            network_tx_bps=0.0,
            disk_read_bps=0.0,
            disk_write_bps=0.0,
            restart_count=0,
            uptime_seconds=3600.0,
            container_state="running",
        )
        session.add(m)
        session.commit()
        detect_anomalies(
            session,
            [{"container_id": container_id, "container_name": container_name, "cpu_percent": 88.5, "memory_percent": 19.5}],
        )
        session.commit()

    incident = (
        session.query(Incident)
        .filter(Incident.container_id == container_id, Incident.status == "open")
        .first()
    )
    assert incident is not None, "Incident should be created after 3 consecutive abnormal samples"
    assert incident.consecutive_samples == 3
    assert incident.severity == "warning"

    # Verify incident_created audit event
    audit_created = (
        session.query(AuditEvent)
        .filter(AuditEvent.event_type == "incident_created", AuditEvent.resource_id == str(incident.id))
        .first()
    )
    assert audit_created is not None

    # Step 2: Automated Diagnosis
    with patch("app.monitoring.diagnosis.DockerLogReader") as MockLogReader:
        mock_reader_inst = MagicMock()
        mock_reader_inst.get_error_logs.return_value = {
            "available": True,
            "lines_scanned": 100,
            "matching_lines": [],
        }
        MockLogReader.return_value = mock_reader_inst

        diag = diagnose_incident(session, incident.id)
        assert diag is not None
        assert diag["container_name"] == container_name
        assert "Sustained CPU pressure" in diag["diagnosis"]
        assert diag["confidence"] in ["medium", "high", "low"]
        assert len(diag["evidence"]) > 0

    # Step 3: Request Recovery Approval
    approval = ApprovalRequest(
        incident_id=incident.id,
        container_id=container_id,
        container_name=container_name,
        action="restart_container",
        policy_id=policy.id,
        status="pending",
        requested_at=datetime.now(timezone.utc),
    )
    session.add(approval)
    session.commit()

    # Step 4: Operator Approves
    approval.status = "approved"
    approval.decided_at = datetime.now(timezone.utc)
    approval.decided_by = "SRE-Operator"
    approval.decision_reason = "Approved after telemetry and diagnosis inspection."
    session.commit()

    # Step 5 & 6: Operator Explicitly Executes Recovery
    # Mock Docker and HTTP health checks
    mock_docker_client = MagicMock()
    mock_docker_container = MagicMock()
    mock_docker_container.id = container_id
    mock_docker_container.name = container_name
    mock_docker_container.status = "running"
    mock_docker_container.labels = {
        "com.docker.compose.project": "autoheal",
        "com.docker.compose.service": "target-service",
    }
    mock_docker_client.containers.get.return_value = mock_docker_container

    controller = RecoveryController()

    with patch("docker.from_env", return_value=mock_docker_client):
        with patch.object(controller, "_health_check", return_value="healthy"):
            res = controller.execute(session=session, approval_request_id=approval.id)

            assert res["status"] == "succeeded"
            assert res["health_before"] == "healthy"
            assert res["health_after"] == "healthy"
            mock_docker_container.restart.assert_called_once()

    # Verify atomic single-use status transition on approval
    session.refresh(approval)
    assert approval.status == "executed"

    # Verify persisted RecoveryResult
    recovery_res = (
        session.query(RecoveryResult)
        .filter(RecoveryResult.approval_request_id == approval.id)
        .first()
    )
    assert recovery_res is not None
    assert recovery_res.status == "succeeded"
    assert recovery_res.started_at is not None
    assert recovery_res.completed_at is not None

    # Verify persisted AuditEvent
    audit_succeeded = (
        session.query(AuditEvent)
        .filter(AuditEvent.event_type == "recovery_succeeded", AuditEvent.resource_id == str(approval.id))
        .first()
    )
    assert audit_succeeded is not None

    # Verify incident resolved upon successful recovery
    session.refresh(incident)
    assert incident.status == "resolved"
    assert incident.resolved_at is not None
    assert "successful recovery execution" in (incident.resolution_reason or "")


def test_security_replays_and_unauthorized_containers_blocked(isolated_db):
    """
    Validates security constraints:
    - Replaying already executed approval raises ValueError
    - Attempting recovery on unauthorized container is blocked
    """
    session, SessionFactory, policy = isolated_db

    # Create executed approval
    approval = ApprovalRequest(
        incident_id=999,
        container_id="some-id",
        container_name="autoheal-target",
        action="restart_container",
        policy_id=policy.id,
        status="executed",
        requested_at=datetime.now(timezone.utc),
    )
    session.add(approval)
    session.commit()

    controller = RecoveryController()
    
    # Replay attempt
    with pytest.raises(ValueError, match="already been executed"):
        controller.execute(session=session, approval_request_id=approval.id)

    # Unauthorized container attempt
    unauthorized_incident = Incident(
        id=998,
        container_id="foreign-db",
        container_name="ridenow-postgres",
        metric_name="cpu_percent",
        severity="critical",
        observed_value=99.0,
        threshold_value=80.0,
        consecutive_samples=3,
        description="Unauthorized foreign container anomaly",
        status="open",
        first_seen=datetime.now(timezone.utc),
        last_seen=datetime.now(timezone.utc),
    )
    session.add(unauthorized_incident)

    unauthorized_approval = ApprovalRequest(
        incident_id=998,
        container_id="foreign-db",
        container_name="ridenow-postgres",
        action="restart_container",
        policy_id=policy.id,
        status="approved",
        requested_at=datetime.now(timezone.utc),
    )
    session.add(unauthorized_approval)
    session.commit()

    mock_docker_client = MagicMock()
    mock_container = MagicMock()
    mock_container.id = unauthorized_approval.container_id
    mock_container.name = unauthorized_approval.container_name
    mock_container.labels = {
        "com.docker.compose.project": "ridenow",
        "com.docker.compose.service": "target-service",
    }
    mock_docker_client.containers.get.return_value = mock_container

    with patch("docker.from_env", return_value=mock_docker_client):
        with pytest.raises(ValueError, match="Container is outside the authorized AutoHeal project"):
            controller.execute(session=session, approval_request_id=unauthorized_approval.id)
