import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException, Request

from app.database.database import SessionLocal
from app.database.models import (
    Application,
    ContainerMetric,
    IngestedTelemetrySignal,
    IngestionCredential,
)
from app.monitoring.detector import detect_anomalies

router = APIRouter(
    prefix="/otlp",
    tags=["OTLP Ingestion Gateway"],
)


def _authenticate_ingestion_token(
    session,
    authorization: Optional[str],
    x_autoheal_token: Optional[str],
) -> tuple[Application, IngestionCredential]:
    """
    Authenticate an OTLP request strictly from its scoped ingestion token.
    Never trusts an application_id supplied in the telemetry payload.
    """
    raw_token = None
    if authorization and authorization.startswith("Bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif x_autoheal_token:
        raw_token = x_autoheal_token.strip()

    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing OTLP ingestion credential.")

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    cred = (
        session.query(IngestionCredential)
        .filter(IngestionCredential.token_hash == token_hash)
        .first()
    )
    if not cred:
        raise HTTPException(status_code=401, detail="Invalid OTLP ingestion credential.")
    if cred.revoked_at is not None:
        raise HTTPException(status_code=403, detail="OTLP ingestion credential has been revoked.")
    if cred.expires_at is not None:
        exp = cred.expires_at if cred.expires_at.tzinfo else cred.expires_at.replace(tzinfo=timezone.utc)
        if exp < now:
            raise HTTPException(status_code=403, detail="OTLP ingestion credential has expired.")

    app_rec = session.query(Application).filter(Application.id == cred.application_id).first()
    if not app_rec:
        raise HTTPException(status_code=404, detail="Enrolled application not found.")

    return app_rec, cred


def _extract_otlp_numeric_metrics(payload: dict[str, Any]) -> tuple[float, float, int]:
    """
    Extract CPU % and Memory %/bytes from standard OTLP resourceMetrics JSON
    or simplified JSON payloads.
    """
    cpu = float(payload.get("cpu_percent", 0.0))
    mem_pct = float(payload.get("memory_percent", 0.0))
    mem_bytes = int(payload.get("memory_usage_bytes", 0))

    for rm in payload.get("resourceMetrics", []):
        for sm in rm.get("scopeMetrics", []):
            for metric in sm.get("metrics", []):
                mname = (metric.get("name") or "").lower()
                dps = (
                    metric.get("gauge", {}).get("dataPoints", [])
                    or metric.get("sum", {}).get("dataPoints", [])
                )
                if not dps:
                    continue
                dp = dps[-1]
                val = dp.get("asDouble") if dp.get("asDouble") is not None else dp.get("asInt", 0)
                try:
                    num = float(val)
                except (TypeError, ValueError):
                    continue
                if "cpu" in mname:
                    cpu = num
                elif "memory_percent" in mname or "mem_pct" in mname:
                    mem_pct = num
                elif "memory" in mname and "bytes" in mname:
                    mem_bytes = int(num)
                    if mem_pct == 0.0:
                        mem_pct = round((mem_bytes / (512 * 1024 * 1024)) * 100.0, 2)

    return round(cpu, 2), round(mem_pct, 2), mem_bytes


@router.post("/v1/metrics")
async def ingest_otlp_metrics(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_autoheal_token: Optional[str] = Header(default=None),
):
    """Receive OTLP HTTP metrics authenticated by application-scoped token."""
    payload = await request.json()
    session = SessionLocal()
    try:
        app_rec, _ = _authenticate_ingestion_token(session, authorization, x_autoheal_token)
        if not app_rec.metrics_enabled:
            raise HTTPException(status_code=403, detail="Metrics ingestion is disabled for this application.")

        now = datetime.now(timezone.utc)
        app_rec.status = "connected"
        app_rec.last_ingested_at = now

        cpu, mem_pct, mem_bytes = _extract_otlp_numeric_metrics(payload)

        metric_row = ContainerMetric(
            container_id=app_rec.app_uid,
            container_name=app_rec.name,
            timestamp=now,
            cpu_percent=cpu,
            memory_usage_bytes=mem_bytes,
            memory_limit_bytes=512 * 1024 * 1024,
            memory_percent=mem_pct,
            network_rx_bytes=0,
            network_tx_bytes=0,
            disk_read_bytes=0,
            disk_write_bytes=0,
            container_state="running",
        )
        session.add(metric_row)
        session.add(
            IngestedTelemetrySignal(
                organization_id=app_rec.organization_id,
                application_id=app_rec.id,
                signal_type="metrics",
                payload=json.dumps(payload),
                timestamp=now,
            )
        )
        session.flush()

        detect_anomalies(
            session,
            [{
                "container_id": app_rec.app_uid,
                "container_name": app_rec.name,
                "cpu_percent": cpu,
                "memory_percent": mem_pct,
            }],
        )
        session.commit()

        return {
            "status": "ingested",
            "signal": "metrics",
            "organization_id": app_rec.organization_id,
            "application_id": app_rec.app_uid,
            "cpu_percent": cpu,
            "memory_percent": mem_pct,
        }
    finally:
        session.close()


@router.post("/v1/logs")
async def ingest_otlp_logs(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_autoheal_token: Optional[str] = Header(default=None),
):
    """Receive OTLP HTTP logs authenticated by application-scoped token."""
    payload = await request.json()
    session = SessionLocal()
    try:
        app_rec, _ = _authenticate_ingestion_token(session, authorization, x_autoheal_token)
        if not app_rec.logs_enabled:
            raise HTTPException(status_code=403, detail="Logs ingestion is disabled for this application.")

        now = datetime.now(timezone.utc)
        app_rec.status = "connected"
        app_rec.last_ingested_at = now

        session.add(
            IngestedTelemetrySignal(
                organization_id=app_rec.organization_id,
                application_id=app_rec.id,
                signal_type="logs",
                payload=json.dumps(payload),
                timestamp=now,
            )
        )
        session.commit()
        return {
            "status": "ingested",
            "signal": "logs",
            "organization_id": app_rec.organization_id,
            "application_id": app_rec.app_uid,
        }
    finally:
        session.close()


@router.post("/v1/traces")
async def ingest_otlp_traces(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_autoheal_token: Optional[str] = Header(default=None),
):
    """Receive OTLP HTTP traces authenticated by application-scoped token."""
    payload = await request.json()
    session = SessionLocal()
    try:
        app_rec, _ = _authenticate_ingestion_token(session, authorization, x_autoheal_token)
        if not app_rec.traces_enabled:
            raise HTTPException(status_code=403, detail="Traces ingestion is disabled for this application.")

        now = datetime.now(timezone.utc)
        app_rec.status = "connected"
        app_rec.last_ingested_at = now

        session.add(
            IngestedTelemetrySignal(
                organization_id=app_rec.organization_id,
                application_id=app_rec.id,
                signal_type="traces",
                payload=json.dumps(payload),
                timestamp=now,
            )
        )
        session.commit()
        return {
            "status": "ingested",
            "signal": "traces",
            "organization_id": app_rec.organization_id,
            "application_id": app_rec.app_uid,
        }
    finally:
        session.close()
