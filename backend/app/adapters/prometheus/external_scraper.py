import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.database.models import AuditEvent, ExternalTarget, Incident

logger = logging.getLogger("autoheal.external_prometheus")

PROM_LINE_RE = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{[^}]*\})?\s+([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?|NaN|[+-]?Inf)"
)

DEFAULT_FILE_SD_PATH = (
    Path(__file__).resolve().parents[4]
    / "infrastructure"
    / "prometheus"
    / "targets"
    / "external_websites.json"
)


class ExternalWebsiteCollector:
    """
    Scrapes Prometheus /metrics endpoints exposed by externally deployed websites
    and syncs them with Prometheus file_sd_configs for unified alerting and modeling.
    """

    _prev_cpu_seconds: dict[int, tuple[float, float]] = {}

    def __init__(self, timeout: float = 4.0):
        self.timeout = timeout

    @staticmethod
    def parse_prometheus_text(text: str) -> dict[str, float]:
        """Parse Prometheus text exposition format into a metric_name -> value map."""
        metrics: dict[str, float] = {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = PROM_LINE_RE.match(line)
            if not match:
                continue
            name, raw_val = match.group(1), match.group(2)
            try:
                val = float(raw_val)
            except ValueError:
                continue
            if val != val:  # NaN check
                continue
            # Sum multiple label series for counters like http_requests_total
            if name in metrics:
                metrics[name] += val
            else:
                metrics[name] = val
        return metrics

    @staticmethod
    def sync_prometheus_file_sd(session, file_sd_path: Path | None = None) -> None:
        """Write enabled external websites to Prometheus file_sd_configs JSON."""
        path = file_sd_path or Path(
            os.getenv("PROMETHEUS_EXTERNAL_SD_PATH", str(DEFAULT_FILE_SD_PATH))
        )
        targets = (
            session.query(ExternalTarget)
            .filter(ExternalTarget.enabled == True)  # noqa: E712
            .all()
        )

        sd_entries = []
        for t in targets:
            parsed = urlparse(t.metrics_url)
            host_port = parsed.netloc
            if not host_port:
                continue
            scheme = parsed.scheme or "http"
            metrics_path = parsed.path or "/metrics"
            if parsed.query:
                metrics_path = f"{metrics_path}?{parsed.query}"

            sd_entries.append(
                {
                    "targets": [host_port],
                    "labels": {
                        "__scheme__": scheme,
                        "__metrics_path__": metrics_path,
                        "container_name": t.name,
                        "service": t.name,
                        "environment": t.environment,
                        "target_type": "deployed_website",
                    },
                }
            )

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(sd_entries, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed to write Prometheus file_sd_configs at %s: %s", path, exc)

    def scrape_target(self, target: ExternalTarget) -> dict[str, Any]:
        """Scrape a single deployed website's Prometheus /metrics endpoint."""
        now_ts = time.monotonic()
        start = time.perf_counter()

        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            resp = client.get(target.metrics_url)
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            resp.raise_for_status()
            parsed = self.parse_prometheus_text(resp.text)

        # Determine CPU %
        cpu_percent = 0.0
        if "autoheal_process_cpu_percent" in parsed:
            cpu_percent = parsed["autoheal_process_cpu_percent"]
        elif "process_cpu_percent" in parsed:
            cpu_percent = parsed["process_cpu_percent"]
        elif "process_cpu_seconds_total" in parsed:
            curr_cpu_sec = parsed["process_cpu_seconds_total"]
            prev = self._prev_cpu_seconds.get(target.id)
            if prev is not None:
                prev_cpu_sec, prev_ts = prev
                dt = now_ts - prev_ts
                if dt > 0 and curr_cpu_sec >= prev_cpu_sec:
                    cpu_percent = ((curr_cpu_sec - prev_cpu_sec) / dt) * 100.0
            self._prev_cpu_seconds[target.id] = (curr_cpu_sec, now_ts)

        # Determine Memory bytes and %
        mem_bytes = int(
            parsed.get("autoheal_process_memory_bytes")
            or parsed.get("process_resident_memory_bytes")
            or parsed.get("nodejs_heap_size_used_bytes")
            or parsed.get("go_memstats_alloc_bytes")
            or 0
        )
        mem_limit_bytes = max(1, target.memory_limit_mb) * 1024 * 1024
        mem_percent = parsed.get(
            "autoheal_container_memory_percent",
            round((mem_bytes / mem_limit_bytes) * 100.0, 2),
        )

        # Check application health flag if exposed
        app_failure = parsed.get("autoheal_api_failure_enabled", 0.0) > 0.5

        http_reqs = parsed.get("http_requests_total", 0.0) or parsed.get(
            "http_server_requests_seconds_count", 0.0
        )

        return {
            "status": "down" if app_failure else "up",
            "latency_ms": latency_ms,
            "cpu_percent": round(min(100.0, max(0.0, cpu_percent)), 2),
            "memory_usage_bytes": mem_bytes,
            "memory_limit_bytes": mem_limit_bytes,
            "memory_percent": round(min(100.0, max(0.0, mem_percent)), 2),
            "http_requests_total": http_reqs,
            "metrics_count": len(parsed),
            "raw_sample": dict(list(parsed.items())[:15]),
            "error": "Application health failure flag active" if app_failure else None,
        }

    def _evaluate_availability_incident(
        self,
        session,
        target: ExternalTarget,
        is_up: bool,
        error_msg: str | None,
    ) -> None:
        """Create or auto-resolve an availability incident for an external website."""
        now = datetime.now(timezone.utc)
        container_id = f"website-{target.id}"

        existing_open = (
            session.query(Incident)
            .filter(
                Incident.container_id == container_id,
                Incident.metric_name == "availability",
                Incident.status == "open",
            )
            .first()
        )

        if not is_up:
            desc = (
                f"Deployed website '{target.name}' ({target.metrics_url}) is unreachable or unhealthy: "
                f"{error_msg or 'Scrape failed'}"
            )
            if existing_open:
                existing_open.last_seen = now
                existing_open.consecutive_samples += 1
                existing_open.description = desc
            else:
                inc = Incident(
                    container_id=container_id,
                    container_name=target.name,
                    metric_name="availability",
                    severity="critical",
                    observed_value=0.0,
                    threshold_value=1.0,
                    consecutive_samples=1,
                    description=desc,
                    status="open",
                    first_seen=now,
                    last_seen=now,
                )
                session.add(inc)
                session.flush()
                session.add(
                    AuditEvent(
                        event_type="incident_created",
                        resource_type="incident",
                        resource_id=str(inc.id),
                        actor="external-prometheus-scraper",
                        details=json.dumps({
                            "website_name": target.name,
                            "metrics_url": target.metrics_url,
                            "severity": "critical",
                            "error": error_msg,
                        }),
                        timestamp=now,
                    )
                )
        elif existing_open:
            reason = f"Deployed website '{target.name}' responded healthy (200 OK)."
            existing_open.status = "resolved"
            existing_open.resolved_at = now
            existing_open.resolution_reason = reason
            existing_open.last_seen = now
            session.add(
                AuditEvent(
                    event_type="incident_resolved",
                    resource_type="incident",
                    resource_id=str(existing_open.id),
                    actor="external-prometheus-scraper",
                    details=json.dumps({
                        "incident_id": existing_open.id,
                        "website_name": target.name,
                        "reason": reason,
                    }),
                    timestamp=now,
                )
            )

    def collect(self, session) -> list[dict[str, Any]]:
        """Scrape all enabled external websites and return standardized telemetry records."""
        targets = (
            session.query(ExternalTarget)
            .filter(ExternalTarget.enabled == True)  # noqa: E712
            .all()
        )
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        records: list[dict[str, Any]] = []

        for target in targets:
            container_id = f"website-{target.id}"
            try:
                res = self.scrape_target(target)
                is_up = res["status"] == "up"
                target.last_status = res["status"]
                target.last_latency_ms = res["latency_ms"]
                target.last_scraped_at = now
                target.last_error = res["error"]

                self._evaluate_availability_incident(session, target, is_up, res["error"])

                records.append(
                    {
                        "container_id": container_id,
                        "container_name": target.name,
                        "timestamp": now_iso,
                        "cpu_percent": res["cpu_percent"],
                        "memory_usage_bytes": res["memory_usage_bytes"],
                        "memory_limit_bytes": res["memory_limit_bytes"],
                        "memory_percent": res["memory_percent"],
                        "network_rx_bytes": int(res["http_requests_total"]),
                        "network_tx_bytes": 0,
                        "disk_read_bytes": 0,
                        "disk_write_bytes": 0,
                        "network_rx_bps": round(res["latency_ms"], 2),
                        "network_tx_bps": 0.0,
                        "disk_read_bps": 0.0,
                        "disk_write_bps": 0.0,
                        "restart_count": 0,
                        "uptime_seconds": 0.0,
                        "container_state": "running" if is_up else "unhealthy",
                        "telemetry_source": "prometheus_external",
                    }
                )
            except Exception as exc:
                err_msg = str(exc)
                target.last_status = "down"
                target.last_scraped_at = now
                target.last_error = err_msg
                self._evaluate_availability_incident(session, target, False, err_msg)
                logger.warning("Failed scraping external website %s (%s): %s", target.name, target.metrics_url, err_msg)

        session.commit()
        return records
