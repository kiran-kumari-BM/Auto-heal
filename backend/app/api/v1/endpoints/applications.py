import hashlib
import json
import os
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.v1.endpoints.auth import _decode_token
from app.database.database import SessionLocal
from app.database.models import (
    Application,
    AuditEvent,
    ContainerMetric,
    IngestedTelemetrySignal,
    IngestionCredential,
)

router = APIRouter(
    prefix="/applications",
    tags=["Application Registry & Credentials"],
)


def _require_org_user(authorization: Optional[str]) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    return _decode_token(token)


def _hash_ingestion_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _build_collector_yaml(app_uid: str, app_name: str, otlp_endpoint: str, token_placeholder: str) -> str:
    return f"""receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
      http:
        endpoint: 0.0.0.0:4318
  prometheus:
    config:
      scrape_configs:
        - job_name: '{app_uid}'
          scrape_interval: 10s
          static_configs:
            - targets: ['localhost:5000']

processors:
  batch:
    timeout: 5s
  resource:
    attributes:
      - key: service.name
        value: "{app_name}"
        action: upsert

exporters:
  otlphttp/autoheal:
    endpoint: "{otlp_endpoint}"
    headers:
      Authorization: "Bearer {token_placeholder}"

service:
  pipelines:
    metrics:
      receivers: [otlp, prometheus]
      processors: [resource, batch]
      exporters: [otlphttp/autoheal]
    logs:
      receivers: [otlp]
      processors: [resource, batch]
      exporters: [otlphttp/autoheal]
    traces:
      receivers: [otlp]
      processors: [resource, batch]
      exporters: [otlphttp/autoheal]
"""


def _build_sdk_instructions(technology: str, app_name: str, otlp_endpoint: str) -> list[str]:
    tech = technology.lower()
    if "python" in tech or "flask" in tech:
        return [
            "pip install opentelemetry-distro opentelemetry-exporter-otlp",
            "opentelemetry-bootstrap -a install",
            f'export OTEL_SERVICE_NAME="{app_name}"',
            f'export OTEL_EXPORTER_OTLP_ENDPOINT="{otlp_endpoint}"',
            'export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <YOUR_INGESTION_TOKEN>"',
            "opentelemetry-instrument python app.py",
        ]
    if "node" in tech:
        return [
            "npm install @opentelemetry/sdk-node @opentelemetry/auto-instrumentations-node @opentelemetry/exporter-metrics-otlp-http",
            f'export OTEL_SERVICE_NAME="{app_name}"',
            f'export OTEL_EXPORTER_OTLP_ENDPOINT="{otlp_endpoint}"',
            'export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <YOUR_INGESTION_TOKEN>"',
            "node --require @opentelemetry/auto-instrumentations-node/register server.js",
        ]
    if "java" in tech:
        return [
            "curl -L -O https://github.com/open-telemetry/opentelemetry-java-instrumentation/releases/latest/download/opentelemetry-javaagent.jar",
            f'export OTEL_SERVICE_NAME="{app_name}"',
            f'export OTEL_EXPORTER_OTLP_ENDPOINT="{otlp_endpoint}"',
            'export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <YOUR_INGESTION_TOKEN>"',
            "java -javaagent:opentelemetry-javaagent.jar -jar target/app.jar",
        ]
    return [
        f'export OTEL_SERVICE_NAME="{app_name}"',
        f'export OTEL_EXPORTER_OTLP_ENDPOINT="{otlp_endpoint}"',
        'export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <YOUR_INGESTION_TOKEN>"',
        "Start your OpenTelemetry Collector or SDK pointing to the OTLP endpoint above.",
    ]


class ApplicationCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    description: str = Field(default="", max_length=1000)
    technology: str = Field(default="Python / Flask", max_length=100)
    environment: str = Field(default="Development", max_length=50)
    metrics_enabled: bool = True
    logs_enabled: bool = True
    traces_enabled: bool = True


@router.get("")
def list_applications(authorization: Optional[str] = Header(default=None)):
    """List all applications belonging to the authenticated organization."""
    user = _require_org_user(authorization)
    org_id = user["sub"]

    session = SessionLocal()
    try:
        apps = (
            session.query(Application)
            .filter(Application.organization_id == org_id)
            .order_by(Application.created_at.desc())
            .all()
        )
        results = []
        for app_rec in apps:
            active_cred = (
                session.query(IngestionCredential)
                .filter(
                    IngestionCredential.application_id == app_rec.id,
                    IngestionCredential.revoked_at.is_(None),
                )
                .order_by(IngestionCredential.created_at.desc())
                .first()
            )
            signal_count = (
                session.query(IngestedTelemetrySignal)
                .filter(IngestedTelemetrySignal.application_id == app_rec.id)
                .count()
            )
            results.append({
                "id": app_rec.id,
                "app_uid": app_rec.app_uid,
                "organization_id": app_rec.organization_id,
                "name": app_rec.name,
                "description": app_rec.description,
                "technology": app_rec.technology,
                "environment": app_rec.environment,
                "metrics_enabled": app_rec.metrics_enabled,
                "logs_enabled": app_rec.logs_enabled,
                "traces_enabled": app_rec.traces_enabled,
                "status": app_rec.status,
                "last_ingested_at": app_rec.last_ingested_at.isoformat() if app_rec.last_ingested_at else None,
                "created_at": app_rec.created_at.isoformat(),
                "active_credential": {
                    "token_prefix": active_cred.token_prefix,
                    "created_at": active_cred.created_at.isoformat(),
                    "revoked": False,
                } if active_cred else None,
                "ingested_signals_count": signal_count,
            })
        return {"total": len(results), "applications": results}
    finally:
        session.close()


@router.post("")
def enroll_application(
    payload: ApplicationCreateRequest,
    request: Request,
    authorization: Optional[str] = Header(default=None),
):
    """
    Enroll a new application under the authenticated organization.
    Generates an Application ID and a scoped Ingestion Token (shown once!).
    """
    user = _require_org_user(authorization)
    org_id = user["sub"]

    session = SessionLocal()
    try:
        app_uid = f"app_{secrets.token_hex(4)}"
        raw_token = f"otel_app_{secrets.token_hex(20)}"
        token_hash = _hash_ingestion_token(raw_token)
        token_prefix = f"{raw_token[:15]}••••"

        app_rec = Application(
            app_uid=app_uid,
            organization_id=org_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            technology=payload.technology.strip(),
            environment=payload.environment.strip(),
            metrics_enabled=payload.metrics_enabled,
            logs_enabled=payload.logs_enabled,
            traces_enabled=payload.traces_enabled,
            status="pending_connection",
        )
        session.add(app_rec)
        session.flush()

        cred = IngestionCredential(
            application_id=app_rec.id,
            token_prefix=token_prefix,
            token_hash=token_hash,
        )
        session.add(cred)

        session.add(
            AuditEvent(
                event_type="application_enrolled",
                resource_type="application",
                resource_id=app_uid,
                actor=user["email"],
                details=json.dumps({
                    "organization_id": org_id,
                    "name": app_rec.name,
                    "technology": app_rec.technology,
                    "environment": app_rec.environment,
                }),
                timestamp=datetime.now(timezone.utc),
            )
        )
        session.commit()
        session.refresh(app_rec)

        base_url = os.getenv("AUTOHEAL_PUBLIC_INGEST_URL", str(request.base_url).rstrip("/"))
        otlp_endpoint = f"{base_url}/api/v1/otlp"

        supported_signals = []
        if app_rec.metrics_enabled:
            supported_signals.append("metrics")
        if app_rec.logs_enabled:
            supported_signals.append("logs")
        if app_rec.traces_enabled:
            supported_signals.append("traces")

        return {
            "application": {
                "id": app_rec.id,
                "app_uid": app_rec.app_uid,
                "organization_id": app_rec.organization_id,
                "name": app_rec.name,
                "description": app_rec.description,
                "technology": app_rec.technology,
                "environment": app_rec.environment,
                "supported_signals": supported_signals,
                "status": app_rec.status,
            },
            "otlp_ingestion_endpoint": otlp_endpoint,
            "ingestion_token": raw_token,
            "token_warning": "Shown once. Store securely in your application or OpenTelemetry Collector configuration.",
            "otel_collector_config": _build_collector_yaml(app_uid, app_rec.name, otlp_endpoint, raw_token),
            "sdk_instructions": _build_sdk_instructions(app_rec.technology, app_rec.name, otlp_endpoint),
        }
    finally:
        session.close()


@router.post("/{app_uid}/rotate-token")
def rotate_application_token(
    app_uid: str,
    authorization: Optional[str] = Header(default=None),
):
    """Revoke existing tokens for the application and issue a new one (shown once)."""
    user = _require_org_user(authorization)
    org_id = user["sub"]
    now = datetime.now(timezone.utc)

    session = SessionLocal()
    try:
        app_rec = (
            session.query(Application)
            .filter(Application.app_uid == app_uid, Application.organization_id == org_id)
            .first()
        )
        if not app_rec:
            raise HTTPException(status_code=404, detail="Application not found for this organization.")

        active_creds = (
            session.query(IngestionCredential)
            .filter(IngestionCredential.application_id == app_rec.id, IngestionCredential.revoked_at.is_(None))
            .all()
        )
        for c in active_creds:
            c.revoked_at = now

        raw_token = f"otel_app_{secrets.token_hex(20)}"
        new_cred = IngestionCredential(
            application_id=app_rec.id,
            token_prefix=f"{raw_token[:15]}••••",
            token_hash=_hash_ingestion_token(raw_token),
        )
        session.add(new_cred)
        session.add(
            AuditEvent(
                event_type="credential_rotated",
                resource_type="application",
                resource_id=app_uid,
                actor=user["email"],
                details=json.dumps({"organization_id": org_id, "new_prefix": new_cred.token_prefix}),
                timestamp=now,
            )
        )
        session.commit()

        return {
            "app_uid": app_uid,
            "ingestion_token": raw_token,
            "token_prefix": new_cred.token_prefix,
            "token_warning": "Shown once. Previous tokens have been revoked.",
        }
    finally:
        session.close()


@router.post("/{app_uid}/revoke")
def revoke_application_tokens(
    app_uid: str,
    authorization: Optional[str] = Header(default=None),
):
    """Revoke all active ingestion tokens for an application."""
    user = _require_org_user(authorization)
    org_id = user["sub"]
    now = datetime.now(timezone.utc)

    session = SessionLocal()
    try:
        app_rec = (
            session.query(Application)
            .filter(Application.app_uid == app_uid, Application.organization_id == org_id)
            .first()
        )
        if not app_rec:
            raise HTTPException(status_code=404, detail="Application not found for this organization.")

        active_creds = (
            session.query(IngestionCredential)
            .filter(IngestionCredential.application_id == app_rec.id, IngestionCredential.revoked_at.is_(None))
            .all()
        )
        for c in active_creds:
            c.revoked_at = now

        session.add(
            AuditEvent(
                event_type="credential_revoked",
                resource_type="application",
                resource_id=app_uid,
                actor=user["email"],
                details=json.dumps({"organization_id": org_id, "revoked_count": len(active_creds)}),
                timestamp=now,
            )
        )
        session.commit()
        return {"app_uid": app_uid, "revoked": True, "revoked_count": len(active_creds)}
    finally:
        session.close()


@router.get("/{app_uid}/telemetry")
def get_application_telemetry(
    app_uid: str,
    authorization: Optional[str] = Header(default=None),
):
    """Return tenant-isolated metrics, logs, and traces for an enrolled application."""
    user = _require_org_user(authorization)
    org_id = user["sub"]

    session = SessionLocal()
    try:
        app_rec = (
            session.query(Application)
            .filter(Application.app_uid == app_uid, Application.organization_id == org_id)
            .first()
        )
        if not app_rec:
            raise HTTPException(status_code=404, detail="Application not found for this organization.")

        metrics = (
            session.query(ContainerMetric)
            .filter(ContainerMetric.container_id == app_rec.app_uid)
            .order_by(ContainerMetric.timestamp.desc())
            .limit(30)
            .all()
        )
        signals = (
            session.query(IngestedTelemetrySignal)
            .filter(
                IngestedTelemetrySignal.application_id == app_rec.id,
                IngestedTelemetrySignal.organization_id == org_id,
            )
            .order_by(IngestedTelemetrySignal.timestamp.desc())
            .limit(50)
            .all()
        )

        return {
            "app_uid": app_rec.app_uid,
            "name": app_rec.name,
            "status": app_rec.status,
            "metrics": [
                {
                    "timestamp": m.timestamp.isoformat(),
                    "cpu_percent": m.cpu_percent,
                    "memory_percent": m.memory_percent,
                    "memory_usage_bytes": m.memory_usage_bytes,
                }
                for m in reversed(metrics)
            ],
            "signals": [
                {
                    "id": s.id,
                    "signal_type": s.signal_type,
                    "payload": json.loads(s.payload),
                    "timestamp": s.timestamp.isoformat(),
                }
                for s in signals
            ],
        }
    finally:
        session.close()
