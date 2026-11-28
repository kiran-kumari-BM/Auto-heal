import asyncio
import logging
import os
from datetime import datetime, timezone
from app.monitoring.detector import detect_anomalies
from app.adapters.docker.telemetry import DockerTelemetry
from app.adapters.prometheus.external_scraper import ExternalWebsiteCollector
from app.adapters.prometheus.telemetry import PrometheusTelemetry
from app.database.database import SessionLocal
from app.database.models import ContainerMetric

logger = logging.getLogger("autoheal.monitoring")


class TelemetryWorker:
    def __init__(self, interval: int = 10):
        self.interval = interval
        self.stop_event = asyncio.Event()

    def _save_metrics(self, records: list[dict]):
        session = SessionLocal()

        try:
            for record in records:
                # Do not persist failed collection records.
                if "error" in record:
                    logger.warning(
                        "Telemetry failed for %s: %s",
                        record.get("container_name"),
                        record["error"],
                    )
                    continue

                timestamp = datetime.fromisoformat(
                    record["timestamp"]
                )

                metric = ContainerMetric(
                    container_id=record["container_id"],
                    container_name=record["container_name"],
                    timestamp=timestamp,
                    cpu_percent=record["cpu_percent"],
                    memory_usage_bytes=record["memory_usage_bytes"],
                    memory_limit_bytes=record["memory_limit_bytes"],
                    memory_percent=record["memory_percent"],
                    network_rx_bytes=record["network_rx_bytes"],
                    network_tx_bytes=record["network_tx_bytes"],
                    disk_read_bytes=record["disk_read_bytes"],
                    disk_write_bytes=record["disk_write_bytes"],
                    network_rx_bps=record.get("network_rx_bps", 0.0),
                    network_tx_bps=record.get("network_tx_bps", 0.0),
                    disk_read_bps=record.get("disk_read_bps", 0.0),
                    disk_write_bps=record.get("disk_write_bps", 0.0),
                    restart_count=record.get("restart_count", 0),
                    uptime_seconds=record.get("uptime_seconds", 0.0),
                    container_state=record.get("container_state", "running"),
                )

                session.add(metric)

            session.flush()
            incidents=detect_anomalies(session, records)
            for incident in incidents:
                logger.warning(
                    "ANOMALY DETECTED | severity=%s | container=%s | metric=%s | value=%.2f%%",
                    incident.severity,
                    incident.container_name,
                    incident.metric_name,
                    incident.observed_value,
                )
            session.commit()

        except Exception:
            session.rollback()
            logger.exception("Failed to save telemetry metrics")
            raise

        finally:
            session.close()

    async def run(self):
        docker_collector = None
        prom_collector = PrometheusTelemetry()
        source_mode = os.getenv("TELEMETRY_SOURCE", "prometheus").lower()

        logger.info(
            "Starting telemetry worker: source=%s, interval=%s seconds",
            source_mode,
            self.interval,
        )

        try:
            if source_mode == "docker":
                docker_collector = await asyncio.to_thread(DockerTelemetry)

            while not self.stop_event.is_set():
                try:
                    records = []
                    used_source = None

                    if source_mode in ("prometheus", "auto"):
                        try:
                            records = await asyncio.to_thread(
                                prom_collector.collect
                            )
                            if records:
                                used_source = "prometheus"
                        except Exception as exc:
                            logger.warning(
                                "Prometheus collection failed: %s", exc
                            )

                    if source_mode == "auto" and not records:
                        if docker_collector is None:
                            docker_collector = await asyncio.to_thread(
                                DockerTelemetry
                            )

                    if source_mode in ("docker", "auto") and not records:
                        if docker_collector is None:
                            raise RuntimeError(
                                "Docker telemetry source is not initialized"
                            )
                        records = await asyncio.to_thread(
                            docker_collector.collect
                        )
                        used_source = "docker"

                    if source_mode not in ("prometheus", "docker", "auto"):
                        raise ValueError(
                            f"Unsupported TELEMETRY_SOURCE: {source_mode}"
                        )

                    # Collect readings from any registered external deployed websites
                    def _collect_external():
                        ext_session = SessionLocal()
                        try:
                            return ExternalWebsiteCollector().collect(ext_session)
                        finally:
                            ext_session.close()

                    ext_records = await asyncio.to_thread(_collect_external)
                    if ext_records:
                        records = list(records) + ext_records

                    if records:
                        await asyncio.to_thread(self._save_metrics, records)

                    logger.info(
                        "Telemetry cycle completed via %s: %s containers",
                        used_source or source_mode,
                        sum(1 for r in records if "error" not in r),
                    )

                except Exception:
                    logger.exception("Telemetry collection cycle failed")

                try:
                    await asyncio.wait_for(
                        self.stop_event.wait(),
                        timeout=self.interval,
                    )
                except asyncio.TimeoutError:
                    pass

        finally:
            prom_collector.close()
            if docker_collector is not None:
                await asyncio.to_thread(docker_collector.close)

            logger.info("Telemetry worker stopped")

    def stop(self):
        self.stop_event.set()
