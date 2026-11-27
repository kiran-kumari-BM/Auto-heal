from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Query
from sqlalchemy import desc

from app.database.database import SessionLocal
from app.database.models import ContainerMetric

router = APIRouter(
    prefix="/telemetry",
    tags=["Telemetry History"],
)


@router.get("/history")
def get_telemetry_history(
    container_name: Optional[str] = None,
    minutes: int = Query(default=60, ge=1, le=10080),
    limit: int = Query(default=500, ge=1, le=5000),
):
    session = SessionLocal()

    try:
        # SQLite stores these timestamps without timezone information.
        cutoff = (
            datetime.now(timezone.utc) - timedelta(minutes=minutes)
        ).replace(tzinfo=None)

        query = session.query(ContainerMetric).filter(
            ContainerMetric.timestamp >= cutoff
        )

        if container_name:
            query = query.filter(
                ContainerMetric.container_name == container_name
            )

        records = (
            query.order_by(desc(ContainerMetric.timestamp))
            .limit(limit)
            .all()
        )

        return {
            "count": len(records),
            "filters": {
                "container_name": container_name,
                "minutes": minutes,
                "limit": limit,
            },
            "history": [
                {
                    "container_id": record.container_id,
                    "container_name": record.container_name,
                    "timestamp": record.timestamp.isoformat(),
                    "cpu_percent": record.cpu_percent,
                    "memory_usage_bytes": record.memory_usage_bytes,
                    "memory_limit_bytes": record.memory_limit_bytes,
                    "memory_percent": record.memory_percent,
                    "network_rx_bytes": record.network_rx_bytes,
                    "network_tx_bytes": record.network_tx_bytes,
                    "disk_read_bytes": record.disk_read_bytes,
                    "disk_write_bytes": record.disk_write_bytes,
                    "network_rx_bps": record.network_rx_bps or 0.0,
                    "network_tx_bps": record.network_tx_bps or 0.0,
                    "disk_read_bps": record.disk_read_bps or 0.0,
                    "disk_write_bps": record.disk_write_bps or 0.0,
                    "restart_count": record.restart_count or 0,
                    "uptime_seconds": record.uptime_seconds or 0.0,
                    "container_state": record.container_state or "running",
                }
                for record in records
            ],
        }

    finally:
        session.close()