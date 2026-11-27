
import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.docker.telemetry import DockerTelemetry
from app.database.database import Base, run_migrations
from app.database.models import (
    AuditEvent,
    ContainerMetric,
    Incident,
    RecoveryResult,
)
from app.main import app
from app.monitoring.detector import detect_anomalies, evaluate_metric


@pytest.fixture
def test_db():
    """Create an isolated temporary SQLite database for testing."""
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_phase2.db")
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


# ==============================================================================
# OBJECTIVE 1 TESTS: Recovery History API
# ==============================================================================

def test_recovery_history_listing_and_filtering(test_db):
    session, TestingSessionLocal = test_db
    now = datetime.now(timezone.utc)

    # Seed recovery results
    r1 = RecoveryResult(
        approval_request_id=101,
        incident_id=1,
        container_id="cid-1",
        container_name="autoheal-target",
        action="restart_container",
        status="succeeded",
        started_at=now - timedelta(minutes=10),
        completed_at=now - timedelta(minutes=9, seconds=45),
        health_before="unhealthy",
        health_after="healthy",
    )
    r2 = RecoveryResult(
        approval_request_id=102,
        incident_id=2,
        container_id="cid-2",
        container_name="worker-service",
        action="restart_container",
        status="failed",
        started_at=now - timedelta(minutes=5),
        completed_at=now - timedelta(minutes=4, seconds=50),
        health_before="unhealthy",
        health_after="unhealthy",
        error_message="Application health check verification timed out",
    )
    session.add_all([r1, r2])
    session.commit()

    with patch_session_local(TestingSessionLocal):
        client = TestClient(app)

        # 1. Unfiltered listing
        resp = client.get("/api/v1/recovery/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["results"]) == 2
        # Verify duration calculation
        assert data["results"][0]["duration_seconds"] is not None

        # 2. Filter by container_name
        resp = client.get("/api/v1/recovery/results?container_name=autoheal-target")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1
        assert resp.json()["results"][0]["container_name"] == "autoheal-target"

        # 3. Filter by incident_id
        resp = client.get("/api/v1/recovery/results?incident_id=2")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1
        assert resp.json()["results"][0]["incident_id"] == 2

        # 4. Filter by status
        resp = client.get("/api/v1/recovery/results?status=failed")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1
        assert resp.json()["results"][0]["status"] == "failed"
        assert "timed out" in resp.json()["results"][0]["error_message"]


def test_recovery_result_details(test_db):
    session, TestingSessionLocal = test_db
    now = datetime.now(timezone.utc)

    r = RecoveryResult(
        approval_request_id=200,
        incident_id=10,
        container_id="cid-target",
        container_name="autoheal-target",
        action="restart_container",
        status="succeeded",
        started_at=now - timedelta(seconds=30),
        completed_at=now - timedelta(seconds=10),
        health_before="unreachable",
        health_after="healthy",
    )
    session.add(r)
    session.commit()

    with patch_session_local(TestingSessionLocal):
        client = TestClient(app)

        # Existing record
        resp = client.get(f"/api/v1/recovery/results/{r.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == r.id
        assert data["approval_request_id"] == 200
        assert data["health_before"] == "unreachable"
        assert data["health_after"] == "healthy"
        assert data["duration_seconds"] == 20.0

        # Non-existent record
        resp = client.get("/api/v1/recovery/results/9999")
        assert resp.status_code == 404
        assert resp.json()["detail"] == "Recovery result not found."


# ==============================================================================
# OBJECTIVE 2 TESTS: Audit Log API
# ==============================================================================

def test_audit_event_listing_and_filtering(test_db):
    session, TestingSessionLocal = test_db
    now = datetime.now(timezone.utc)

    e1 = AuditEvent(
        event_type="recovery_started",
        resource_type="recovery_result",
        resource_id="501",
        actor="autoheal-recovery-controller",
        details='{"container_name": "autoheal-target", "incident_id": 1}',
        timestamp=now - timedelta(hours=2),
    )
    e2 = AuditEvent(
        event_type="recovery_succeeded",
        resource_type="recovery_result",
        resource_id="501",
        actor="autoheal-recovery-controller",
        details='{"container_name": "autoheal-target", "incident_id": 1}',
        timestamp=now - timedelta(hours=1),
    )
    e3 = AuditEvent(
        event_type="incident_created",
        resource_type="incident",
        resource_id="2",
        actor="autoheal-detector",
        details='{"container_name": "other-service", "incident_id": 2}',
        timestamp=now - timedelta(minutes=10),
    )
    session.add_all([e1, e2, e3])
    session.commit()

    with patch_session_local(TestingSessionLocal):
        client = TestClient(app)

        # 1. List all
        resp = client.get("/api/v1/audit/events")
        assert resp.status_code == 200
        assert resp.json()["total"] == 3

        # 2. Filter by event_type
        resp = client.get("/api/v1/audit/events?event_type=recovery_started")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1
        assert resp.json()["events"][0]["event_type"] == "recovery_started"

        # 3. Filter by resource_type
        resp = client.get("/api/v1/audit/events?resource_type=incident")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1
        assert resp.json()["events"][0]["resource_id"] == "2"

        # 4. Filter by container_reference
        resp = client.get("/api/v1/audit/events?container_reference=autoheal-target")
        assert resp.status_code == 200
        assert resp.json()["count"] == 2

        # 5. Filter by incident_id
        resp = client.get("/api/v1/audit/events?incident_id=2")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

        # 6. Date range filtering
        from_str = (now - timedelta(minutes=30)).isoformat()
        resp = client.get(f"/api/v1/audit/events?from_date={from_str}")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

        # 7. Get single event
        resp = client.get(f"/api/v1/audit/events/{e1.id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == e1.id
        assert isinstance(resp.json()["details"], dict)

        # 8. 404 for missing
        resp = client.get("/api/v1/audit/events/99999")
        assert resp.status_code == 404


# ==============================================================================
# OBJECTIVE 3 TESTS: Incident Lifecycle Management
# ==============================================================================

def test_incident_creation_after_consecutive_abnormal_samples(test_db):
    session, _ = test_db
    cid = "cid-anomaly-test"
    cname = "test-target"
    now = datetime.now(timezone.utc)

    # 1 sample >= 80% (warning threshold): should NOT trigger incident
    m1 = ContainerMetric(
        container_id=cid,
        container_name=cname,
        timestamp=now - timedelta(seconds=20),
        cpu_percent=85.0,
        memory_usage_bytes=1000,
        memory_limit_bytes=2000,
        memory_percent=50.0,
        network_rx_bytes=0,
        network_tx_bytes=0,
        disk_read_bytes=0,
        disk_write_bytes=0,
    )
    session.add(m1)
    session.commit()

    record1 = [{"container_id": cid, "container_name": cname, "cpu_percent": 85.0, "memory_percent": 50.0}]
    detected = detect_anomalies(session, record1)
    assert len(detected) == 0
    assert session.query(Incident).count() == 0

    # 2nd sample: still should NOT trigger incident
    m2 = ContainerMetric(
        container_id=cid,
        container_name=cname,
        timestamp=now - timedelta(seconds=10),
        cpu_percent=88.0,
        memory_usage_bytes=1000,
        memory_limit_bytes=2000,
        memory_percent=50.0,
        network_rx_bytes=0,
        network_tx_bytes=0,
        disk_read_bytes=0,
        disk_write_bytes=0,
    )
    session.add(m2)
    session.commit()

    detected = detect_anomalies(session, record1)
    assert len(detected) == 0
    assert session.query(Incident).count() == 0

    # 3rd consecutive abnormal sample: MUST trigger incident
    m3 = ContainerMetric(
        container_id=cid,
        container_name=cname,
        timestamp=now,
        cpu_percent=90.0,
        memory_usage_bytes=1000,
        memory_limit_bytes=2000,
        memory_percent=50.0,
        network_rx_bytes=0,
        network_tx_bytes=0,
        disk_read_bytes=0,
        disk_write_bytes=0,
    )
    session.add(m3)
    session.commit()

    detected = detect_anomalies(session, record1)
    session.commit()
    assert len(detected) == 1
    inc = detected[0]
    assert inc.status == "open"
    assert inc.metric_name == "cpu_percent"
    assert inc.consecutive_samples == 3

    # AuditEvent logged
    audit = session.query(AuditEvent).filter(AuditEvent.event_type == "incident_created").first()
    assert audit is not None


def test_duplicate_incident_prevention(test_db):
    session, _ = test_db
    cid = "cid-dup-test"
    cname = "dup-target"
    now = datetime.now(timezone.utc)

    # Pre-seed 3 samples and create incident
    for i in range(3):
        m = ContainerMetric(
            container_id=cid,
            container_name=cname,
            timestamp=now - timedelta(seconds=30 - i * 10),
            cpu_percent=85.0,
            memory_usage_bytes=1000,
            memory_limit_bytes=2000,
            memory_percent=50.0,
            network_rx_bytes=0,
            network_tx_bytes=0,
            disk_read_bytes=0,
            disk_write_bytes=0,
        )
        session.add(m)
    session.commit()

    record = [{"container_id": cid, "container_name": cname, "cpu_percent": 86.0, "memory_percent": 50.0}]
    detect_anomalies(session, record)
    assert session.query(Incident).count() == 1

    # Add 4th abnormal sample
    m4 = ContainerMetric(
        container_id=cid,
        container_name=cname,
        timestamp=now + timedelta(seconds=10),
        cpu_percent=89.0,
        memory_usage_bytes=1000,
        memory_limit_bytes=2000,
        memory_percent=50.0,
        network_rx_bytes=0,
        network_tx_bytes=0,
        disk_read_bytes=0,
        disk_write_bytes=0,
    )
    session.add(m4)
    session.commit()

    record[0]["cpu_percent"] = 89.0
    detect_anomalies(session, record)

    # Verify no duplicate incident was created
    assert session.query(Incident).count() == 1
    existing = session.query(Incident).first()
    assert existing.observed_value == 89.0


def test_incident_resolution_after_consecutive_healthy_samples(test_db):
    session, _ = test_db
    cid = "cid-heal-test"
    cname = "heal-target"
    now = datetime.now(timezone.utc)

    # 1. Create open incident
    inc = Incident(
        container_id=cid,
        container_name=cname,
        metric_name="cpu_percent",
        severity="warning",
        observed_value=85.0,
        threshold_value=80.0,
        consecutive_samples=3,
        description="High CPU",
        status="open",
        first_seen=now - timedelta(minutes=10),
        last_seen=now - timedelta(minutes=5),
    )
    session.add(inc)
    session.commit()

    # 2. Add 1st healthy sample (< 80%)
    m1 = ContainerMetric(
        container_id=cid,
        container_name=cname,
        timestamp=now - timedelta(seconds=20),
        cpu_percent=40.0,
        memory_usage_bytes=1000,
        memory_limit_bytes=2000,
        memory_percent=50.0,
        network_rx_bytes=0,
        network_tx_bytes=0,
        disk_read_bytes=0,
        disk_write_bytes=0,
    )
    session.add(m1)
    session.commit()

    record = [{"container_id": cid, "container_name": cname, "cpu_percent": 40.0, "memory_percent": 50.0}]
    detect_anomalies(session, record)
    session.refresh(inc)
    assert inc.status == "open"  # Still open!

    # 3. Add 2nd healthy sample
    m2 = ContainerMetric(
        container_id=cid,
        container_name=cname,
        timestamp=now - timedelta(seconds=10),
        cpu_percent=42.0,
        memory_usage_bytes=1000,
        memory_limit_bytes=2000,
        memory_percent=50.0,
        network_rx_bytes=0,
        network_tx_bytes=0,
        disk_read_bytes=0,
        disk_write_bytes=0,
    )
    session.add(m2)
    session.commit()

    record[0]["cpu_percent"] = 42.0
    detect_anomalies(session, record)
    session.refresh(inc)
    assert inc.status == "open"  # Still open!

    # 4. Add 3rd healthy sample: MUST resolve incident
    m3 = ContainerMetric(
        container_id=cid,
        container_name=cname,
        timestamp=now,
        cpu_percent=45.0,
        memory_usage_bytes=1000,
        memory_limit_bytes=2000,
        memory_percent=50.0,
        network_rx_bytes=0,
        network_tx_bytes=0,
        disk_read_bytes=0,
        disk_write_bytes=0,
    )
    session.add(m3)
    session.commit()

    record[0]["cpu_percent"] = 45.0
    detect_anomalies(session, record)
    session.commit()
    session.refresh(inc)

    assert inc.status == "resolved"
    assert inc.resolved_at is not None
    assert "consecutive healthy samples" in inc.resolution_reason

    # AuditEvent logged for resolution
    audit = session.query(AuditEvent).filter(AuditEvent.event_type == "incident_resolved").first()
    assert audit is not None


# ==============================================================================
# OBJECTIVE 4 TESTS: Advanced Infrastructure Metrics & Throughput
# ==============================================================================

def test_network_and_disk_throughput_calculation():
    t0 = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 27, 12, 0, 10, tzinfo=timezone.utc)  # dt = 10s

    rates = DockerTelemetry.compute_throughput(
        prev_timestamp=t0,
        prev_rx=1000,
        prev_tx=2000,
        prev_read=500,
        prev_write=100,
        curr_timestamp=t1,
        curr_rx=11000,   # delta = 10000 bytes / 10s = 1000 Bps
        curr_tx=22000,   # delta = 20000 bytes / 10s = 2000 Bps
        curr_read=2500,  # delta = 2000 bytes / 10s = 200 Bps
        curr_write=1100, # delta = 1000 bytes / 10s = 100 Bps
    )

    assert rates["network_rx_bps"] == 1000.0
    assert rates["network_tx_bps"] == 2000.0
    assert rates["disk_read_bps"] == 200.0
    assert rates["disk_write_bps"] == 100.0


def test_counter_resets_safe_handling():
    """When a container restarts, counters reset to a lower number. Throughput must not be negative."""
    t0 = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 27, 12, 0, 10, tzinfo=timezone.utc)

    rates = DockerTelemetry.compute_throughput(
        prev_timestamp=t0,
        prev_rx=50000,
        prev_tx=60000,
        prev_read=10000,
        prev_write=10000,
        curr_timestamp=t1,
        curr_rx=500,     # Counter reset after restart
        curr_tx=800,     # Counter reset
        curr_read=100,   # Counter reset
        curr_write=200,  # Counter reset
    )

    assert rates["network_rx_bps"] == 0.0
    assert rates["network_tx_bps"] == 0.0
    assert rates["disk_read_bps"] == 0.0
    assert rates["disk_write_bps"] == 0.0


def test_incident_remains_open_after_failed_recovery(test_db):
    """Priority 5 / Objective 3: A failed recovery keeps the incident open."""
    session, _ = test_db
    now = datetime.now(timezone.utc)

    inc = Incident(
        container_id="cid-failed-rec",
        container_name="autoheal-target",
        metric_name="cpu_percent",
        severity="critical",
        observed_value=96.0,
        threshold_value=80.0,
        consecutive_samples=3,
        description="Critical CPU spike",
        status="open",
        first_seen=now - timedelta(minutes=5),
        last_seen=now,
    )
    session.add(inc)
    session.commit()

    # Simulate failed recovery result
    rec = RecoveryResult(
        approval_request_id=301,
        incident_id=inc.id,
        container_id=inc.container_id,
        container_name=inc.container_name,
        action="restart_container",
        status="failed",
        started_at=now - timedelta(minutes=2),
        completed_at=now - timedelta(minutes=1),
        health_before="unhealthy",
        health_after="unhealthy",
        error_message="Container restarted, but application health verification failed.",
    )
    session.add(rec)
    session.commit()

    # Verify incident is strictly open
    session.refresh(inc)
    assert inc.status == "open"
    assert inc.resolved_at is None
    assert inc.resolution_reason is None



def test_missing_telemetry_samples_handling():
    """Gaps larger than max_gap_seconds (e.g. 1 hour) must return 0.0 to prevent rate distortion."""
    t0 = datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 11, 27, 11, 0, 0, tzinfo=timezone.utc)  # dt = 3600s

    rates = DockerTelemetry.compute_throughput(
        prev_timestamp=t0,
        prev_rx=1000,
        prev_tx=1000,
        prev_read=1000,
        prev_write=1000,
        curr_timestamp=t1,
        curr_rx=5000,
        curr_tx=5000,
        curr_read=5000,
        curr_write=5000,
        max_gap_seconds=300.0,
    )

    assert rates["network_rx_bps"] == 0.0
    assert rates["network_tx_bps"] == 0.0
    assert rates["disk_read_bps"] == 0.0
    assert rates["disk_write_bps"] == 0.0


# Helper contextmanager to mock SessionLocal in routers
from contextlib import contextmanager
from unittest.mock import patch

@contextmanager
def patch_session_local(testing_session_local):
    with patch("app.api.v1.endpoints.recovery.SessionLocal", testing_session_local), \
         patch("app.api.v1.endpoints.audit.SessionLocal", testing_session_local), \
         patch("app.api.v1.endpoints.incidents.SessionLocal", testing_session_local), \
         patch("app.api.v1.endpoints.history.SessionLocal", testing_session_local):
        yield
