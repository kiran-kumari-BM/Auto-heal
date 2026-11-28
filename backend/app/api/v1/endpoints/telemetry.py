
import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request

from app.adapters.docker.telemetry import DockerTelemetry
from app.adapters.prometheus.telemetry import PrometheusTelemetry
from app.database.database import SessionLocal
from app.database.models import AuditEvent

router = APIRouter(
    prefix="/telemetry",
    tags=["Telemetry"],
)


@router.post("/alertmanager/webhook")
async def alertmanager_webhook(request: Request):
    """Receive firing/resolved alert notifications from Prometheus Alertmanager."""
    payload = await request.json()
    alerts = payload.get("alerts", [])
    session = SessionLocal()
    try:
        for alert in alerts:
            labels = alert.get("labels", {})
            annotations = alert.get("annotations", {})
            alert_name = labels.get("alertname", "UnknownAlert")
            status = alert.get("status", "firing")
            container = labels.get("container_name", "unknown")

            event = AuditEvent(
                event_type=f"alertmanager_{status}",
                resource_type="alert",
                resource_id=container,
                actor="alertmanager",
                details=json.dumps({
                    "alertname": alert_name,
                    "status": status,
                    "severity": labels.get("severity", "warning"),
                    "summary": annotations.get("summary", ""),
                    "description": annotations.get("description", ""),
                }),
                timestamp=datetime.now(timezone.utc),
            )
            session.add(event)
        session.commit()
        return {"received": len(alerts), "status": "ok"}
    finally:
        session.close()


@router.get("/prometheus/status")
def get_prometheus_status():
    """Return Prometheus server connectivity and active scrape target health."""
    prom = PrometheusTelemetry()
    try:
        return prom.get_targets()
    finally:
        prom.close()


@router.get("/prometheus/query")
def query_prometheus(query: str = Query(..., description="PromQL instant query expression")):
    """Execute an instant PromQL query against Prometheus."""
    prom = PrometheusTelemetry()
    try:
        if not prom.is_available():
            raise HTTPException(status_code=503, detail="Prometheus server is not reachable")
        result = prom.query(query)
        return {"query": query, "result": result}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Prometheus query failed: {exc}") from exc
    finally:
        prom.close()


@router.get("/snapshot")
def get_telemetry_snapshot():
    prom = PrometheusTelemetry()
    collector = None

    try:
        results = []
        source = "prometheus"

        try:
            if prom.is_available():
                results = prom.collect()
        except Exception:
            results = []

        if not results:
            source = "docker"
            collector = DockerTelemetry()
            results = collector.collect()

        successful = [
            item for item in results if "error" not in item
        ]

        failed = len(results) - len(successful)

        return {
            "source": source,
            "total": len(results),
            "successful": len(successful),
            "failed": failed,
            "telemetry": results,
        }

    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Telemetry collection failed: {exc}",
        ) from exc

    finally:
        prom.close()
        if collector:
            collector.close()
