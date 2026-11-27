import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.monitoring.demo_service import DEMO_SCENARIOS, demo_service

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


def test_get_demo_status():
    """Verify demo status endpoint returns target container status."""
    response = client.get("/api/v1/demo/status")
    assert response.status_code == 200
    data = response.json()
    assert data["target_container"] == "autoheal-target"
    assert "container_online" in data
    assert "application_health" in data


def test_rejects_unknown_demo_scenario():
    """Verify triggering an invalid scenario is rejected."""
    response = client.post("/api/v1/demo/scenarios/invalid_scenario/start")
    assert response.status_code == 400
    assert "Unknown demonstration scenario" in response.json()["detail"]


def test_demo_reset():
    """Verify resetting demo state succeeds."""
    response = client.post("/api/v1/demo/reset")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "reset"
