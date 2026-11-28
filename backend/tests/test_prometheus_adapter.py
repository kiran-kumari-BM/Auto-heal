from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.adapters.prometheus.telemetry import PrometheusTelemetry
from app.main import app


def test_format_prometheus_exposition():
    records = [
        {
            "container_id": "abc123def456",
            "container_name": "autoheal-target",
            "cpu_percent": 12.5,
            "memory_percent": 42.1,
            "memory_usage_bytes": 215000000,
            "memory_limit_bytes": 536870912,
            "network_rx_bps": 1024.0,
            "network_tx_bps": 512.0,
            "disk_read_bps": 0.0,
            "disk_write_bps": 0.0,
            "uptime_seconds": 120.5,
            "restart_count": 0,
        }
    ]

    output = PrometheusTelemetry.format_prometheus_exposition(records)
    assert "# HELP autoheal_container_cpu_percent" in output
    assert "# TYPE autoheal_container_cpu_percent gauge" in output
    assert 'autoheal_container_cpu_percent{container_name="autoheal-target",container_id="abc123def456"} 12.5' in output
    assert 'autoheal_container_memory_percent{container_name="autoheal-target",container_id="abc123def456"} 42.1' in output


def test_prometheus_telemetry_collect_parses_promql_vectors():
    prom = PrometheusTelemetry(base_url="http://127.0.0.1:9090")

    def fake_query(promql: str):
        vectors = {
            "autoheal_container_cpu_percent": [
                {
                    "metric": {"container_name": "autoheal-target", "container_id": "cid-1"},
                    "value": [1700000000, "27.4"],
                }
            ],
            "autoheal_container_memory_percent": [
                {
                    "metric": {"container_name": "autoheal-target", "container_id": "cid-1"},
                    "value": [1700000000, "65.8"],
                }
            ],
            "autoheal_container_memory_usage_bytes": [
                {
                    "metric": {"container_name": "autoheal-target", "container_id": "cid-1"},
                    "value": [1700000000, "353000000"],
                }
            ],
            "autoheal_container_memory_limit_bytes": [
                {
                    "metric": {"container_name": "autoheal-target", "container_id": "cid-1"},
                    "value": [1700000000, "536870912"],
                }
            ],
        }
        return vectors.get(promql, [])

    with patch.object(prom, "is_available", return_value=True), patch.object(
        prom, "query", side_effect=fake_query
    ):
        records = prom.collect()

    assert len(records) == 1
    rec = records[0]
    assert rec["container_name"] == "autoheal-target"
    assert rec["container_id"] == "cid-1"
    assert rec["cpu_percent"] == 27.4
    assert rec["memory_percent"] == 65.8
    assert rec["memory_usage_bytes"] == 353000000
    assert rec["telemetry_source"] == "prometheus"
    prom.close()


def test_metrics_endpoint_exposes_prometheus_format():
    mock_collector = MagicMock()
    mock_collector.collect.return_value = [
        {
            "container_id": "cid-99",
            "container_name": "autoheal-target",
            "cpu_percent": 3.2,
            "memory_percent": 15.0,
            "memory_usage_bytes": 80000000,
            "memory_limit_bytes": 536870912,
            "network_rx_bps": 0.0,
            "network_tx_bps": 0.0,
            "disk_read_bps": 0.0,
            "disk_write_bps": 0.0,
            "uptime_seconds": 60.0,
            "restart_count": 0,
        }
    ]

    with patch("app.main.DockerTelemetry", return_value=mock_collector):
        client = TestClient(app)
        resp = client.get("/metrics")

    assert resp.status_code == 200
    assert "autoheal_container_cpu_percent" in resp.text
    assert 'container_name="autoheal-target"' in resp.text


def test_external_website_prometheus_parser():
    from app.adapters.prometheus.external_scraper import ExternalWebsiteCollector

    sample = """
# HELP process_cpu_seconds_total Total user and system CPU time spent in seconds.
# TYPE process_cpu_seconds_total counter
process_cpu_seconds_total 14.25
# HELP process_resident_memory_bytes Resident memory size in bytes.
# TYPE process_resident_memory_bytes gauge
process_resident_memory_bytes 104857600
# HELP http_requests_total Total HTTP requests
# TYPE http_requests_total counter
http_requests_total{method="GET",status="200"} 120
http_requests_total{method="POST",status="200"} 30
"""
    parsed = ExternalWebsiteCollector.parse_prometheus_text(sample)
    assert parsed["process_cpu_seconds_total"] == 14.25
    assert parsed["process_resident_memory_bytes"] == 104857600.0
    assert parsed["http_requests_total"] == 150.0

