
import os
import tempfile
import concurrent.futures
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.database import Base
from app.database.models import (
    ApprovalRequest,
    AuditEvent,
    ContainerRecoveryLock,
    Incident,
    RecoveryPolicy,
    RecoveryResult,
)
from app.monitoring.recovery_controller import RecoveryController


@pytest.fixture
def db_session():
    """Create an isolated temporary SQLite database for testing, safe for multi-threaded testing."""
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_autoheal.db")
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )
    session = TestingSessionLocal()
    try:
        yield session, TestingSessionLocal
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except OSError:
                pass
        try:
            os.rmdir(temp_dir)
        except OSError:
            pass


def create_baseline_data(session):
    """Seed baseline incident, policy, and approved request."""
    incident = Incident(
        container_id="test-cid-123",
        container_name="autoheal-target",
        metric_name="cpu_percent",
        severity="warning",
        observed_value=85.0,
        threshold_value=80.0,
        consecutive_samples=3,
        description="CPU anomaly in test target service",
        status="open",
        first_seen=datetime.now(timezone.utc),
        last_seen=datetime.now(timezone.utc),
    )
    session.add(incident)
    session.flush()

    policy = RecoveryPolicy(
        policy_name="autoheal-target-restart-policy",
        action="restart_container",
        target_label="com.docker.compose.service=target-service",
        enabled=True,
        requires_approval=True,
        max_attempts=1,
        cooldown_seconds=300,
    )
    session.add(policy)
    session.flush()

    approval = ApprovalRequest(
        incident_id=incident.id,
        container_id=incident.container_id,
        container_name=incident.container_name,
        action="restart_container",
        policy_id=policy.id,
        status="approved",
        requested_at=datetime.now(timezone.utc),
        decided_at=datetime.now(timezone.utc),
        decided_by="test-operator",
        decision_reason="Authorized for test execution",
    )
    session.add(approval)
    session.commit()
    session.refresh(incident)
    session.refresh(policy)
    session.refresh(approval)

    return incident, policy, approval


def create_mock_container(
    container_id="test-cid-123",
    container_name="autoheal-target",
    project="autoheal",
    service="target-service",
    status="running",
):
    container = MagicMock()
    container.id = container_id
    container.name = container_name
    container.status = status
    container.labels = {
        "com.docker.compose.project": project,
        "com.docker.compose.service": service,
    }
    container.attrs = {
        "NetworkSettings": {
            "Ports": {
                "8001/tcp": [{"HostPort": "8001"}]
            }
        }
    }
    return container


# ==============================================================================
# TEST CASES
# ==============================================================================

def test_successful_recovery_lifecycle(db_session):
    """Priority 5: Verified successful recovery marks approval executed, incident resolved."""
    session, _ = db_session
    incident, policy, approval = create_baseline_data(session)

    mock_container = create_mock_container()
    controller = RecoveryController()

    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with patch.object(controller, "_health_check", return_value="healthy"):
            res = controller.execute(
                session=session,
                approval_request_id=approval.id,
                health_check_attempts=1,
                health_check_interval=0,
            )

    assert res["status"] == "succeeded"
    assert res["health_after"] == "healthy"

    # Verify ApprovalRequest transition: approved -> executing -> executed
    session.refresh(approval)
    assert approval.status == "executed"

    # Verify Incident resolved
    session.refresh(incident)
    assert incident.status == "resolved"

    # Verify RecoveryResult recorded
    rec_result = (
        session.query(RecoveryResult)
        .filter(RecoveryResult.id == res["recovery_result_id"])
        .first()
    )
    assert rec_result is not None
    assert rec_result.status == "succeeded"
    assert rec_result.health_after == "healthy"

    # Verify AuditEvents
    events = (
        session.query(AuditEvent)
        .filter(AuditEvent.event_type.in_(["recovery_started", "recovery_succeeded"]))
        .all()
    )
    assert len(events) == 2

    # Verify container lock released
    active_locks = session.query(ContainerRecoveryLock).all()
    assert len(active_locks) == 0


def test_duplicate_approval_execution_rejected(db_session):
    """Priority 1: A terminal approval cannot be executed again (HTTP 409 single-use)."""
    session, _ = db_session
    incident, policy, approval = create_baseline_data(session)

    mock_container = create_mock_container()
    controller = RecoveryController()

    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with patch.object(controller, "_health_check", return_value="healthy"):
            controller.execute(
                session=session,
                approval_request_id=approval.id,
                health_check_attempts=1,
                health_check_interval=0,
            )

    # Second execution attempt
    with pytest.raises(ValueError, match="already been executed"):
        controller.execute(
            session=session,
            approval_request_id=approval.id,
            health_check_attempts=1,
            health_check_interval=0,
        )


def test_concurrent_execution_race_condition(db_session):
    """Priority 1: Multiple threads executing the same approval concurrently -> only 1 succeeds."""
    session, SessionLocal = db_session
    incident, policy, approval = create_baseline_data(session)

    mock_container = create_mock_container()
    controller = RecoveryController()

    results = []
    errors = []

    def execute_worker():
        worker_session = SessionLocal()
        try:
            out = controller.execute(
                session=worker_session,
                approval_request_id=approval.id,
                health_check_attempts=1,
                health_check_interval=0,
            )
            results.append(out)
        except ValueError as err:
            errors.append(str(err))
        finally:
            worker_session.close()

    # Apply patches outside the thread pool so they remain active for all threads throughout execution
    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with patch.object(controller, "_health_check", return_value="healthy"):
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                futures = [executor.submit(execute_worker) for _ in range(5)]
                concurrent.futures.wait(futures)

    # Exactly one thread should succeed
    assert len(results) == 1
    # Exactly four threads should be rejected
    assert len(errors) == 4
    for err in errors:
        assert ("already currently executing" in err or "already been executed" in err)



def test_cross_approval_container_locking(db_session):
    """Priority 2: Different approvals cannot recover the same container simultaneously."""
    session, _ = db_session
    incident, policy, approval1 = create_baseline_data(session)

    # Create a second approval for the same container
    approval2 = ApprovalRequest(
        incident_id=incident.id,
        container_id=incident.container_id,
        container_name=incident.container_name,
        action="restart_container",
        policy_id=policy.id,
        status="approved",
        requested_at=datetime.now(timezone.utc),
        decided_at=datetime.now(timezone.utc),
        decided_by="test-operator-2",
        decision_reason="Second approval for same container",
    )
    session.add(approval2)
    session.commit()

    controller = RecoveryController()

    # Pre-seed an active lock for container held by approval 1
    lock = ContainerRecoveryLock(
        container_id=incident.container_id,
        container_name=incident.container_name,
        approval_request_id=approval1.id,
        lock_token="test-lock-token",
        locked_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=100),
    )
    session.add(lock)
    session.commit()

    # Now attempt to execute approval 2
    with pytest.raises(ValueError, match="currently locked by an active recovery"):
        controller.execute(
            session=session,
            approval_request_id=approval2.id,
        )

    # Verify approval 2 reverted back to approved (so it can be retried later)
    session.refresh(approval2)
    assert approval2.status == "approved"

    # Verify audit event for rejection logged
    rej_event = (
        session.query(AuditEvent)
        .filter(
            AuditEvent.event_type == "recovery_rejected",
            AuditEvent.resource_id == str(approval2.id),
        )
        .first()
    )
    assert rej_event is not None


def test_stale_lock_reconciliation(db_session):
    """Priority 2: Expired container lock is automatically cleaned up and allows execution."""
    session, _ = db_session
    incident, policy, approval = create_baseline_data(session)

    # Insert an expired lock (expired 10 seconds ago)
    stale_lock = ContainerRecoveryLock(
        container_id=incident.container_id,
        container_name=incident.container_name,
        approval_request_id=999,
        lock_token="expired-token",
        locked_at=datetime.now(timezone.utc) - timedelta(seconds=130),
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
    )
    session.add(stale_lock)
    session.commit()

    mock_container = create_mock_container()
    controller = RecoveryController()

    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with patch.object(controller, "_health_check", return_value="healthy"):
            res = controller.execute(
                session=session,
                approval_request_id=approval.id,
                health_check_attempts=1,
                health_check_interval=0,
            )

    assert res["status"] == "succeeded"


def test_cooldown_rejection_with_remaining_time(db_session):
    """Priority 4: Recovery attempted within cooldown window is rejected with exact remaining time."""
    session, _ = db_session
    incident, policy, approval = create_baseline_data(session)

    # Policy cooldown is 300 seconds; seed an attempt from 100 seconds ago
    prior_attempt = RecoveryResult(
        approval_request_id=999,
        incident_id=incident.id,
        container_id=incident.container_id,
        container_name=incident.container_name,
        action="restart_container",
        status="succeeded",
        started_at=datetime.now(timezone.utc) - timedelta(seconds=100),
        completed_at=datetime.now(timezone.utc) - timedelta(seconds=90),
        health_before="healthy",
        health_after="healthy",
    )
    session.add(prior_attempt)
    session.commit()

    mock_container = create_mock_container()
    controller = RecoveryController()

    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with pytest.raises(ValueError, match="Recovery cooldown active") as exc_info:
            controller.execute(
                session=session,
                approval_request_id=approval.id,
            )

        assert "Try again in" in str(exc_info.value)

    # Verify approval reverted to approved so operator can retry after cooldown
    session.refresh(approval)
    assert approval.status == "approved"

    # Verify audit event logged with remaining_cooldown_seconds
    event = (
        session.query(AuditEvent)
        .filter(AuditEvent.event_type == "recovery_rejected")
        .first()
    )
    assert event is not None
    assert "remaining_cooldown_seconds" in event.details


def test_docker_restart_failure_persisted(db_session):
    """Priority 3: Docker restart failure is recorded in RecoveryResult, AuditEvent, approval marked failed."""
    session, _ = db_session
    incident, policy, approval = create_baseline_data(session)

    mock_container = create_mock_container()
    mock_container.restart.side_effect = RuntimeError("Docker engine connection severed")

    controller = RecoveryController()

    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with pytest.raises(ValueError, match="Docker restart failed"):
            controller.execute(
                session=session,
                approval_request_id=approval.id,
            )

    # Verify RecoveryResult created and status is failed
    rec_result = (
        session.query(RecoveryResult)
        .filter(RecoveryResult.approval_request_id == approval.id)
        .first()
    )
    assert rec_result is not None
    assert rec_result.status == "failed"
    assert "Docker engine connection severed" in rec_result.error_message

    # Verify ApprovalRequest marked failed
    session.refresh(approval)
    assert approval.status == "failed"

    # Verify Incident remains open
    session.refresh(incident)
    assert incident.status == "open"

    # Verify AuditEvent failure logged
    event = (
        session.query(AuditEvent)
        .filter(AuditEvent.event_type == "recovery_failed")
        .first()
    )
    assert event is not None


def test_health_check_failure_persisted(db_session):
    """Priority 3 & 5: Health check failure post-restart marks result failed, keeps incident open."""
    session, _ = db_session
    incident, policy, approval = create_baseline_data(session)

    mock_container = create_mock_container()
    controller = RecoveryController()

    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with patch.object(controller, "_health_check", return_value="unhealthy"):
            res = controller.execute(
                session=session,
                approval_request_id=approval.id,
                health_check_attempts=2,
                health_check_interval=0,
            )

    assert res["status"] == "failed"
    assert res["health_after"] == "unhealthy"

    # Approval marked failed
    session.refresh(approval)
    assert approval.status == "failed"

    # Incident remains open
    session.refresh(incident)
    assert incident.status == "open"

    # RecoveryResult status failed
    rec_result = (
        session.query(RecoveryResult)
        .filter(RecoveryResult.id == res["recovery_result_id"])
        .first()
    )
    assert rec_result.status == "failed"
    assert rec_result.health_after == "unhealthy"

    # AuditEvent failed logged
    event = (
        session.query(AuditEvent)
        .filter(AuditEvent.event_type == "recovery_failed")
        .first()
    )
    assert event is not None


def test_unauthorized_container_project_rejected(db_session):
    """Scope safeguard: Container outside authorized compose project rejected without restart."""
    session, _ = db_session
    incident, policy, approval = create_baseline_data(session)

    # Container belonging to another project (e.g. RideNow or malicious)
    mock_container = create_mock_container(project="other-project")

    controller = RecoveryController()

    with patch("docker.from_env") as mock_docker:
        mock_client = MagicMock()
        mock_client.containers.get.return_value = mock_container
        mock_docker.return_value = mock_client

        with pytest.raises(
            ValueError, match="Container is outside the authorized AutoHeal project"
        ):
            controller.execute(
                session=session,
                approval_request_id=approval.id,
            )

    # Verify Docker restart was NEVER called
    mock_container.restart.assert_not_called()

    # Verify no fake RecoveryResult created
    rec_results = session.query(RecoveryResult).all()
    assert len(rec_results) == 0

    # Verify AuditEvent rejection logged
    event = (
        session.query(AuditEvent)
        .filter(AuditEvent.event_type == "recovery_rejected")
        .first()
    )
    assert event is not None
    assert "outside the authorized AutoHeal project" in event.details


def test_api_execute_endpoint_409_on_duplicate(db_session):
    """API endpoint returns 409 Conflict when attempting to re-execute a completed approval."""
    session, TestingSessionLocal = db_session
    incident, policy, approval = create_baseline_data(session)

    from fastapi.testclient import TestClient
    from app.main import app

    mock_container = create_mock_container()

    with patch("app.api.v1.endpoints.approvals.SessionLocal", TestingSessionLocal):
        with patch("docker.from_env") as mock_docker:
            mock_client = MagicMock()
            mock_client.containers.get.return_value = mock_container
            mock_docker.return_value = mock_client

            with patch.object(RecoveryController, "_health_check", return_value="healthy"):
                client = TestClient(app)
                res1 = client.post(f"/api/v1/approvals/{approval.id}/execute")
                assert res1.status_code == 200
                assert res1.json()["status"] == "succeeded"

                # Duplicate call -> HTTP 409 Conflict
                res2 = client.post(f"/api/v1/approvals/{approval.id}/execute")
                assert res2.status_code == 409
                assert "already been executed" in res2.json()["detail"]

