from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.database.database import SessionLocal
from app.main import app
from app.monitoring.demo_service import (
    DEMO_FAILURE_FLAG_PATH,
    DEMO_SCENARIOS,
    TARGET_CONTAINER_NAME,
    demo_service,
)

client = TestClient(app)


def test_list_demo_scenarios():
    """Verify demo scenarios endpoint returns pre-configured scenarios."""
    response = client.get("/api/v1/demo/scenarios")
    assert response.status_code == 200
    data = response.json()
    assert data["target"] == "autoheal-target"
    assert len(data["scenarios"]) == len(DEMO_SCENARIOS)
    scenario_ids = [s["id"] for s in data["scenarios"]]
    assert "high_cpu" in scenario_ids
    assert "high_memory" in scenario_ids
    assert "app_health_failure" in scenario_ids
    assert "recovery_failure" in scenario_ids


def test_get_demo_status_schema():
    """Verify demo status endpoint returns complete lifecycle fields matching frontend expectations."""
    response = client.get("/api/v1/demo/status")
    assert response.status_code == 200
    data = response.json()
    assert data["target_container"] == "autoheal-target"
    assert "container_online" in data
    assert "application_health" in data
    assert "scenario_status" in data
    assert data["scenario_status"] in ("IDLE", "RUNNING", "COMPLETED", "FAILED")
    assert "scenario_duration_seconds" in data
    assert "scenario_remaining_seconds" in data
    assert "workload_running" in data
    assert "last_completed_scenario" in data


def test_rejects_unknown_demo_scenario():
    """Verify triggering an invalid scenario is rejected."""
    response = client.post("/api/v1/demo/scenarios/invalid_scenario/start")
    assert response.status_code == 400
    assert "Unknown demonstration scenario" in response.json()["detail"]


def test_scenario_overlap_prevention():
    """Verify that starting a new scenario while another is RUNNING is rejected with HTTP 409 Conflict."""
    # Simulate an active running scenario
    now = datetime.now(timezone.utc)
    demo_service.active_scenario = "high_cpu"
    demo_service.scenario_status = "RUNNING"
    demo_service.scenario_started_at = now
    demo_service.scenario_duration_seconds = 35

    try:
        response = client.post("/api/v1/demo/scenarios/high_memory/start")
        assert response.status_code == 409
        detail = response.json()["detail"]
        assert "currently RUNNING" in detail
        assert "high_cpu" in detail
    finally:
        # Reset state after test
        db = SessionLocal()
        try:
            demo_service.reset(db)
        finally:
            db.close()


def test_scenario_expiration_and_workload_completion():
    """Verify that when configured duration expires and workload is finished, state transitions to COMPLETED."""
    # Simulate scenario started 50 seconds ago (duration: 45s)
    past_start = datetime.now(timezone.utc) - timedelta(seconds=50)
    demo_service.active_scenario = "high_memory"
    demo_service.scenario_status = "RUNNING"
    demo_service.scenario_started_at = past_start
    demo_service.scenario_duration_seconds = 45

    # Mock container without stress processes
    mock_container = MagicMock()
    mock_container.top.return_value = {
        "Processes": [["root", "1", "0", "0", "12:00", "?", "0:01", "uvicorn app:app"]],
        "Titles": ["UID", "PID", "PPID", "C", "STIME", "TTY", "TIME", "CMD"],
    }

    lifecycle = demo_service.reconcile_lifecycle(mock_container)

    assert lifecycle["scenario_status"] == "COMPLETED"
    assert lifecycle["remaining_seconds"] == 0
    assert lifecycle["workload_running"] is False
    assert demo_service.active_scenario is None
    assert demo_service.last_completed_scenario == "high_memory"


def test_workload_active_prevents_premature_completion():
    """Verify that elapsed duration alone does NOT mark COMPLETED if physical stress process is still running."""
    # Duration elapsed (50s > 45s), but stress process is still detected in container top
    past_start = datetime.now(timezone.utc) - timedelta(seconds=50)
    demo_service.active_scenario = "high_memory"
    demo_service.scenario_status = "RUNNING"
    demo_service.scenario_started_at = past_start
    demo_service.scenario_duration_seconds = 45

    mock_container = MagicMock()
    mock_container.top.return_value = {
        "Processes": [
            ["root", "1", "0", "0", "12:00", "?", "0:01", "uvicorn app:app"],
            ["root", "102", "1", "5", "12:01", "?", "0:05", "python3 -c import time; buf=bytearray(420)"],
        ],
        "Titles": ["UID", "PID", "PPID", "C", "STIME", "TTY", "TIME", "CMD"],
    }

    lifecycle = demo_service.reconcile_lifecycle(mock_container)

    # Must remain RUNNING because physical workload is still active in container
    assert lifecycle["scenario_status"] == "RUNNING"
    assert lifecycle["workload_running"] is True
    assert demo_service.active_scenario == "high_memory"


def test_stale_scenario_elimination_in_status_endpoint():
    """Verify that GET /api/v1/demo/status eliminates stale active_scenario when duration has elapsed."""
    past_start = datetime.now(timezone.utc) - timedelta(seconds=60)
    demo_service.active_scenario = "high_memory"
    demo_service.scenario_status = "RUNNING"
    demo_service.scenario_started_at = past_start
    demo_service.scenario_duration_seconds = 45

    # Mock docker so no stress process is running
    with patch("docker.from_env") as mock_docker:
        mock_cont = MagicMock()
        mock_cont.status = "running"
        mock_cont.id = "0032eb76b43e"
        mock_cont.top.return_value = {
            "Processes": [["root", "1", "0", "0", "12:00", "?", "0:01", "uvicorn app:app"]],
            "Titles": ["UID", "PID", "PPID", "C", "STIME", "TTY", "TIME", "CMD"],
        }
        mock_docker.return_value.containers.get.return_value = mock_cont

        response = client.get("/api/v1/demo/status")
        assert response.status_code == 200
        data = response.json()

        # active_scenario must be null (not stale "high_memory")
        assert data["active_scenario"] is None
        assert data["scenario_status"] == "COMPLETED"
        assert data["last_completed_scenario"] == "high_memory"
        assert data["scenario_remaining_seconds"] == 0
        assert data["workload_running"] is False


def test_demo_reset_restores_healthy_baseline():
    """Verify resetting demo state restores IDLE status, clears flags, and restores container health."""
    db = SessionLocal()
    try:
        demo_service.active_scenario = "high_cpu"
        demo_service.scenario_status = "RUNNING"
        demo_service.scenario_started_at = datetime.now(timezone.utc)
        demo_service.scenario_duration_seconds = 35

        response = client.post("/api/v1/demo/reset")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "reset"
        assert data["scenario_status"] == "IDLE"

        # Verify internal service state
        assert demo_service.active_scenario is None
        assert demo_service.scenario_status == "IDLE"
        assert demo_service.scenario_started_at is None
        assert demo_service.scenario_duration_seconds == 0
    finally:
        db.close()
