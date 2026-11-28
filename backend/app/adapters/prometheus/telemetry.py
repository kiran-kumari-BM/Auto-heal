import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

logger = logging.getLogger("autoheal.prometheus")


class PrometheusTelemetry:
    """
    Telemetry adapter that ingests container and service metrics directly
    from the Prometheus HTTP Query API (/api/v1/query).
    """

    def __init__(self, base_url: Optional[str] = None, timeout: float = 3.0):
        self.base_url = (
            base_url
            or os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090")
        ).rstrip("/")
        self.timeout = timeout
        self._client = httpx.Client(timeout=self.timeout)

    def close(self):
        self._client.close()

    def is_available(self) -> bool:
        """Check whether Prometheus server is reachable and ready."""
        try:
            resp = self._client.get(f"{self.base_url}/-/ready")
            return resp.status_code == 200
        except Exception:
            return False

    def get_targets(self) -> dict[str, Any]:
        """Retrieve active scrape target statuses from Prometheus."""
        try:
            resp = self._client.get(f"{self.base_url}/api/v1/targets")
            resp.raise_for_status()
            payload = resp.json()
            active = payload.get("data", {}).get("activeTargets", [])
            targets = [
                {
                    "job": t.get("labels", {}).get("job"),
                    "instance": t.get("labels", {}).get("instance"),
                    "health": t.get("health"),
                    "last_scrape": t.get("lastScrape"),
                    "scrape_url": t.get("scrapeUrl"),
                }
                for t in active
            ]
            return {
                "available": True,
                "prometheus_url": self.base_url,
                "active_targets": targets,
            }
        except Exception as exc:
            return {
                "available": False,
                "prometheus_url": self.base_url,
                "error": str(exc),
                "active_targets": [],
            }

    def query(self, promql: str) -> list[dict[str, Any]]:
        """Execute an instant PromQL query and return the result vector."""
        resp = self._client.get(
            f"{self.base_url}/api/v1/query",
            params={"query": promql},
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != "success":
            raise RuntimeError(f"Prometheus query failed: {payload}")
        return payload.get("data", {}).get("result", [])

    def _query_metric_map(self, promql: str) -> dict[str, tuple[float, dict[str, str]]]:
        """Return mapping of container_name -> (float_value, metric_labels)."""
        mapping: dict[str, tuple[float, dict[str, str]]] = {}
        try:
            results = self.query(promql)
        except Exception as exc:
            logger.debug("PromQL query '%s' failed: %s", promql, exc)
            return mapping

        for item in results:
            labels = item.get("metric", {})
            cname = labels.get("container_name")
            if not cname:
                continue
            raw_val = item.get("value", [None, None])[1]
            if raw_val is None:
                continue
            try:
                mapping[cname] = (float(raw_val), labels)
            except (TypeError, ValueError):
                continue
        return mapping

    def collect(self) -> list[dict[str, Any]]:
        """
        Collect container telemetry records from Prometheus.

        Queries container-level metrics scraped by Prometheus and formats them
        into AutoHeal's standard telemetry record schema.
        """
        if not self.is_available():
            raise ConnectionError(f"Prometheus is not reachable at {self.base_url}")

        now_iso = datetime.now(timezone.utc).isoformat()

        cpu_map = self._query_metric_map("autoheal_container_cpu_percent")
        mem_pct_map = self._query_metric_map("autoheal_container_memory_percent")
        mem_usage_map = self._query_metric_map("autoheal_container_memory_usage_bytes")
        mem_limit_map = self._query_metric_map("autoheal_container_memory_limit_bytes")
        net_rx_map = self._query_metric_map("autoheal_container_network_rx_bps")
        net_tx_map = self._query_metric_map("autoheal_container_network_tx_bps")
        disk_r_map = self._query_metric_map("autoheal_container_disk_read_bps")
        disk_w_map = self._query_metric_map("autoheal_container_disk_write_bps")
        uptime_map = self._query_metric_map("autoheal_container_uptime_seconds")
        restart_map = self._query_metric_map("autoheal_container_restart_count")

        # Also check direct target app metrics scraped from autoheal-target:8001/metrics
        target_cpu_map = self._query_metric_map("autoheal_process_cpu_percent")
        target_mem_map = self._query_metric_map("autoheal_process_memory_bytes")

        container_names = sorted(
            set(cpu_map.keys())
            | set(mem_pct_map.keys())
            | set(target_cpu_map.keys())
        )

        records: list[dict[str, Any]] = []
        for cname in container_names:
            labels = (
                cpu_map.get(cname, (0.0, {}))[1]
                or mem_pct_map.get(cname, (0.0, {}))[1]
                or target_cpu_map.get(cname, (0.0, {}))[1]
            )
            cid = labels.get("container_id", cname)

            cpu_val = cpu_map[cname][0] if cname in cpu_map else target_cpu_map.get(cname, (0.0, {}))[0]
            mem_usage = int(mem_usage_map[cname][0]) if cname in mem_usage_map else int(target_mem_map.get(cname, (0.0, {}))[0])
            mem_limit = int(mem_limit_map[cname][0]) if cname in mem_limit_map else (512 * 1024 * 1024)
            mem_pct = (
                mem_pct_map[cname][0]
                if cname in mem_pct_map
                else (round((mem_usage / mem_limit) * 100.0, 2) if mem_limit > 0 else 0.0)
            )

            records.append(
                {
                    "container_id": cid,
                    "container_name": cname,
                    "timestamp": now_iso,
                    "cpu_percent": round(cpu_val, 2),
                    "memory_usage_bytes": mem_usage,
                    "memory_limit_bytes": mem_limit,
                    "memory_percent": round(mem_pct, 2),
                    "network_rx_bytes": 0,
                    "network_tx_bytes": 0,
                    "disk_read_bytes": 0,
                    "disk_write_bytes": 0,
                    "network_rx_bps": round(net_rx_map.get(cname, (0.0, {}))[0], 2),
                    "network_tx_bps": round(net_tx_map.get(cname, (0.0, {}))[0], 2),
                    "disk_read_bps": round(disk_r_map.get(cname, (0.0, {}))[0], 2),
                    "disk_write_bps": round(disk_w_map.get(cname, (0.0, {}))[0], 2),
                    "restart_count": int(restart_map.get(cname, (0.0, {}))[0]),
                    "uptime_seconds": round(uptime_map.get(cname, (0.0, {}))[0], 2),
                    "container_state": "running",
                    "telemetry_source": "prometheus",
                }
            )

        return records

    @staticmethod
    def format_prometheus_exposition(records: list[dict[str, Any]]) -> str:
        """
        Format DockerTelemetry records into Prometheus text exposition format
        so Prometheus can scrape all host containers via /metrics.
        """
        metric_specs = [
            ("autoheal_container_cpu_percent", "gauge", "Container CPU utilization percentage", "cpu_percent"),
            ("autoheal_container_memory_percent", "gauge", "Container memory utilization percentage", "memory_percent"),
            ("autoheal_container_memory_usage_bytes", "gauge", "Container memory usage in bytes", "memory_usage_bytes"),
            ("autoheal_container_memory_limit_bytes", "gauge", "Container memory limit in bytes", "memory_limit_bytes"),
            ("autoheal_container_network_rx_bps", "gauge", "Container network receive bytes per second", "network_rx_bps"),
            ("autoheal_container_network_tx_bps", "gauge", "Container network transmit bytes per second", "network_tx_bps"),
            ("autoheal_container_disk_read_bps", "gauge", "Container disk read bytes per second", "disk_read_bps"),
            ("autoheal_container_disk_write_bps", "gauge", "Container disk write bytes per second", "disk_write_bps"),
            ("autoheal_container_uptime_seconds", "gauge", "Container uptime in seconds", "uptime_seconds"),
            ("autoheal_container_restart_count", "gauge", "Container restart count", "restart_count"),
        ]

        valid_records = [r for r in records if "error" not in r]
        lines: list[str] = []

        for prom_name, mtype, help_text, field in metric_specs:
            lines.append(f"# HELP {prom_name} {help_text}")
            lines.append(f"# TYPE {prom_name} {mtype}")
            for rec in valid_records:
                cname = str(rec.get("container_name", "")).replace('"', '\\"')
                cid = str(rec.get("container_id", "")).replace('"', '\\"')
                val = rec.get(field, 0)
                lines.append(f'{prom_name}{{container_name="{cname}",container_id="{cid}"}} {val}')

        return "\n".join(lines) + "\n"
