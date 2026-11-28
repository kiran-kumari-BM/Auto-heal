from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base
from sqlalchemy import Integer, String, Float, DateTime, Boolean, ForeignKey, Text
class ContainerMetric(Base):
    __tablename__ = "container_metrics"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    container_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    container_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    cpu_percent: Mapped[float] = mapped_column(Float, nullable=False)
    memory_usage_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_limit_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_percent: Mapped[float] = mapped_column(Float, nullable=False)

    network_rx_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    network_tx_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    disk_read_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    disk_write_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    network_rx_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=True)
    network_tx_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=True)
    disk_read_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=True)
    disk_write_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=True)
    restart_count: Mapped[int] = mapped_column(Integer, default=0, nullable=True)
    uptime_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=True)
    container_state: Mapped[str] = mapped_column(String(50), default="running", nullable=True)



Index(
    "ix_container_metrics_container_timestamp",
    ContainerMetric.container_id,
    ContainerMetric.timestamp,
)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    container_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )

    container_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    metric_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    observed_value: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    threshold_value: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    consecutive_samples: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="open",
        nullable=False,
        index=True,
    )

    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    resolution_reason: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )



class RecoveryPolicy(Base):
    __tablename__ = "recovery_policies"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    policy_name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    target_label: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    enabled: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
    )

    requires_approval: Mapped[bool] = mapped_column(
        default=True,
        nullable=False,
    )

    max_attempts: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    cooldown_seconds: Mapped[int] = mapped_column(
        Integer,
        default=300,
        nullable=False,
    )

class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    incident_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
    )

    container_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    container_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    policy_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
        index=True,
    )

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    decided_by: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    decision_reason: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    resource_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    resource_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    actor: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    details: Mapped[str] = mapped_column(
        String(2000),
        nullable=False,
    )

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )



class RecoveryResult(Base):
    __tablename__ = "recovery_results"

    id = mapped_column(Integer, primary_key=True, index=True)

    approval_request_id = mapped_column(Integer, nullable=False, index=True)
    incident_id = mapped_column(Integer, nullable=False, index=True)

    container_id = mapped_column(String, nullable=False)
    container_name = mapped_column(String, nullable=False)

    action = mapped_column(String, nullable=False)

    status = mapped_column(String, nullable=False, default="started")

    started_at = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at = mapped_column(DateTime(timezone=True), nullable=True)

    health_before = mapped_column(String, nullable=True)
    health_after = mapped_column(String, nullable=True)

    error_message = mapped_column(Text, nullable=True)


class ContainerRecoveryLock(Base):
    __tablename__ = "container_recovery_locks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    container_id: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
        index=True,
    )
    container_name: Mapped[str] = mapped_column(String(255), nullable=False)
    approval_request_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    lock_token: Mapped[str] = mapped_column(String(64), nullable=False)
    locked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class CompanyUser(Base):
    __tablename__ = "company_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="admin", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )



class ExternalTarget(Base):
    __tablename__ = "external_targets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    metrics_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    environment: Mapped[str] = mapped_column(String(50), default="production", nullable=False)
    memory_limit_mb: Mapped[int] = mapped_column(Integer, default=512, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    last_status: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    last_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )





class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    app_uid: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    organization_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    technology: Mapped[str] = mapped_column(String(100), nullable=False)
    environment: Mapped[str] = mapped_column(String(50), default="Development", nullable=False)
    metrics_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    logs_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    traces_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending_connection", nullable=False)
    last_ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class IngestionCredential(Base):
    __tablename__ = "ingestion_credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    application_id: Mapped[int] = mapped_column(Integer, ForeignKey("applications.id"), nullable=False, index=True)
    token_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IngestedTelemetrySignal(Base):
    __tablename__ = "ingested_telemetry_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    application_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    signal_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
