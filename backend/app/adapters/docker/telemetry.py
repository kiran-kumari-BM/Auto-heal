
from datetime import datetime, timezone
from typing import Any, Optional

import docker
from docker.errors import DockerException, NotFound


class DockerTelemetry:
    """Collect actual resource statistics and compute throughput rates from running containers."""

    def __init__(self):
        self.client = docker.from_env()
        self.client.ping()
        self._prev_metrics: dict[str, dict[str, Any]] = {}

    @staticmethod
    def compute_throughput(
        prev_timestamp: datetime,
        prev_rx: int,
        prev_tx: int,
        prev_read: int,
        prev_write: int,
        curr_timestamp: datetime,
        curr_rx: int,
        curr_tx: int,
        curr_read: int,
        curr_write: int,
        max_gap_seconds: float = 300.0,
    ) -> dict[str, float]:
        """
        Calculate throughput rates (bytes/second) between two successive samples.
        - Handles counter resets safely (e.g. container restart or counter wrapping).
        - Handles missing samples safely (treats large gaps without rate spikes).
        """
        # Ensure UTC timezone awareness for accurate subtraction
        if prev_timestamp.tzinfo is None:
            prev_timestamp = prev_timestamp.replace(tzinfo=timezone.utc)
        if curr_timestamp.tzinfo is None:
            curr_timestamp = curr_timestamp.replace(tzinfo=timezone.utc)

        dt = (curr_timestamp - prev_timestamp).total_seconds()

        if dt <= 0.0 or dt > max_gap_seconds:
            return {
                "network_rx_bps": 0.0,
                "network_tx_bps": 0.0,
                "disk_read_bps": 0.0,
                "disk_write_bps": 0.0,
            }

        rx_diff = curr_rx - prev_rx
        tx_diff = curr_tx - prev_tx
        read_diff = curr_read - prev_read
        write_diff = curr_write - prev_write

        # Counter reset protection: if counter decreased, rate is 0.0
        rx_bps = max(0.0, rx_diff / dt) if rx_diff >= 0 else 0.0
        tx_bps = max(0.0, tx_diff / dt) if tx_diff >= 0 else 0.0
        disk_read_bps = max(0.0, read_diff / dt) if read_diff >= 0 else 0.0
        disk_write_bps = max(0.0, write_diff / dt) if write_diff >= 0 else 0.0

        return {
            "network_rx_bps": round(rx_bps, 2),
            "network_tx_bps": round(tx_bps, 2),
            "disk_read_bps": round(disk_read_bps, 2),
            "disk_write_bps": round(disk_write_bps, 2),
        }

    def collect(self) -> list[dict[str, Any]]:
        results = []

        containers = self.client.containers.list(
            filters={"status": "running"}
        )

        now = datetime.now(timezone.utc)

        for container in containers:
            try:
                container.reload()
                attrs = container.attrs or {}
                state = attrs.get("State", {})
                container_state = state.get("Status", "running")
                restart_count = attrs.get("RestartCount", 0)
                started_at_str = state.get("StartedAt")

                uptime_seconds = 0.0
                if started_at_str:
                    try:
                        cleaned = (
                            started_at_str[:26] + "Z"
                            if len(started_at_str) > 26
                            else started_at_str
                        )
                        st = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
                        uptime_seconds = max(
                            0.0, (now - st).total_seconds()
                        )
                    except Exception:
                        uptime_seconds = 0.0

                stats = container.stats(stream=False)

                cpu_stats = stats.get("cpu_stats", {})
                precpu_stats = stats.get("precpu_stats", {})

                cpu_usage = cpu_stats.get("cpu_usage", {})
                previous_cpu = precpu_stats.get("cpu_usage", {})

                cpu_delta = (
                    cpu_usage.get("total_usage", 0)
                    - previous_cpu.get("total_usage", 0)
                )

                system_delta = (
                    cpu_stats.get("system_cpu_usage", 0)
                    - precpu_stats.get("system_cpu_usage", 0)
                )

                online_cpus = cpu_stats.get(
                    "online_cpus",
                    len(cpu_usage.get("percpu_usage", [])) or 1,
                )

                cpu_percent = 0.0
                if cpu_delta > 0 and system_delta > 0:
                    cpu_percent = (
                        cpu_delta / system_delta
                    ) * online_cpus * 100

                memory_stats = stats.get("memory_stats", {})
                memory_usage = memory_stats.get("usage", 0)
                memory_limit = memory_stats.get("limit", 0)

                memory_percent = (
                    memory_usage / memory_limit * 100
                    if memory_limit else 0.0
                )

                networks = stats.get("networks") or {}
                network_rx = sum(
                    item.get("rx_bytes", 0)
                    for item in networks.values()
                )
                network_tx = sum(
                    item.get("tx_bytes", 0)
                    for item in networks.values()
                )

                block_io = (
                    stats.get("blkio_stats", {})
                    .get("io_service_bytes_recursive") or []
                )

                disk_read = sum(
                    item.get("value", 0)
                    for item in block_io
                    if item.get("op", "").lower() == "read"
                )

                disk_write = sum(
                    item.get("value", 0)
                    for item in block_io
                    if item.get("op", "").lower() == "write"
                )

                # Compute throughput using successive samples
                throughput = {
                    "network_rx_bps": 0.0,
                    "network_tx_bps": 0.0,
                    "disk_read_bps": 0.0,
                    "disk_write_bps": 0.0,
                }

                if container.id in self._prev_metrics:
                    prev = self._prev_metrics[container.id]
                    throughput = self.compute_throughput(
                        prev_timestamp=prev["timestamp"],
                        prev_rx=prev["rx"],
                        prev_tx=prev["tx"],
                        prev_read=prev["read"],
                        prev_write=prev["write"],
                        curr_timestamp=now,
                        curr_rx=network_rx,
                        curr_tx=network_tx,
                        curr_read=disk_read,
                        curr_write=disk_write,
                    )

                self._prev_metrics[container.id] = {
                    "timestamp": now,
                    "rx": network_rx,
                    "tx": network_tx,
                    "read": disk_read,
                    "write": disk_write,
                }

                results.append({
                    "container_id": container.id,
                    "container_name": container.name,
                    "timestamp": now.isoformat(),
                    "cpu_percent": round(cpu_percent, 2),
                    "memory_usage_bytes": memory_usage,
                    "memory_limit_bytes": memory_limit,
                    "memory_percent": round(memory_percent, 2),
                    "network_rx_bytes": network_rx,
                    "network_tx_bytes": network_tx,
                    "disk_read_bytes": disk_read,
                    "disk_write_bytes": disk_write,
                    "network_rx_bps": throughput["network_rx_bps"],
                    "network_tx_bps": throughput["network_tx_bps"],
                    "disk_read_bps": throughput["disk_read_bps"],
                    "disk_write_bps": throughput["disk_write_bps"],
                    "restart_count": restart_count,
                    "uptime_seconds": round(uptime_seconds, 2),
                    "container_state": container_state,
                })

            except (DockerException, NotFound) as exc:
                results.append({
                    "container_id": container.id,
                    "container_name": container.name,
                    "error": str(exc),
                })

        return results

    def close(self):
        self.client.close()
