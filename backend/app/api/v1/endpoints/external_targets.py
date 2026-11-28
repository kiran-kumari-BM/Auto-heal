from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.adapters.prometheus.external_scraper import ExternalWebsiteCollector
from app.database.database import SessionLocal
from app.database.models import ContainerMetric, ExternalTarget

router = APIRouter(
    prefix="/external-targets",
    tags=["External Websites"],
)


class ExternalTargetCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255, description="Unique display name for the deployed website")
    metrics_url: str = Field(..., min_length=5, max_length=1024, description="Prometheus /metrics endpoint URL")
    environment: str = Field(default="production", max_length=50)
    memory_limit_mb: int = Field(default=512, ge=32, le=65536)


@router.get("")
def list_external_targets():
    """List all registered deployed websites and their latest Prometheus readings."""
    session = SessionLocal()
    try:
        targets = session.query(ExternalTarget).order_by(ExternalTarget.id.asc()).all()
        items = []
        for t in targets:
            latest = (
                session.query(ContainerMetric)
                .filter(ContainerMetric.container_id == f"website-{t.id}")
                .order_by(ContainerMetric.timestamp.desc())
                .first()
            )
            items.append({
                "id": t.id,
                "name": t.name,
                "metrics_url": t.metrics_url,
                "environment": t.environment,
                "memory_limit_mb": t.memory_limit_mb,
                "enabled": t.enabled,
                "last_status": t.last_status,
                "last_latency_ms": t.last_latency_ms,
                "last_scraped_at": t.last_scraped_at.isoformat() if t.last_scraped_at else None,
                "last_error": t.last_error,
                "latest_metrics": {
                    "cpu_percent": latest.cpu_percent,
                    "memory_percent": latest.memory_percent,
                    "memory_usage_bytes": latest.memory_usage_bytes,
                    "timestamp": latest.timestamp.isoformat(),
                } if latest else None,
            })
        return {"total": len(items), "targets": items}
    finally:
        session.close()


@router.post("")
def create_external_target(payload: ExternalTargetCreate):
    """Register a deployed website with an embedded Prometheus /metrics endpoint."""
    session = SessionLocal()
    try:
        existing = session.query(ExternalTarget).filter(ExternalTarget.name == payload.name.strip()).first()
        if existing:
            raise HTTPException(status_code=409, detail=f"Target '{payload.name}' already exists.")

        target = ExternalTarget(
            name=payload.name.strip(),
            metrics_url=payload.metrics_url.strip(),
            environment=payload.environment.strip() or "production",
            memory_limit_mb=payload.memory_limit_mb,
            enabled=True,
            last_status="unknown",
        )
        session.add(target)
        session.commit()
        session.refresh(target)

        # Sync with Prometheus file_sd_configs
        ExternalWebsiteCollector.sync_prometheus_file_sd(session)

        # Perform an immediate initial scrape
        collector = ExternalWebsiteCollector()
        try:
            res = collector.scrape_target(target)
            target.last_status = res["status"]
            target.last_latency_ms = res["latency_ms"]
            target.last_scraped_at = datetime.now(timezone.utc)
            target.last_error = res["error"]
            session.commit()
        except Exception as exc:
            target.last_status = "down"
            target.last_scraped_at = datetime.now(timezone.utc)
            target.last_error = str(exc)
            session.commit()

        return {
            "id": target.id,
            "name": target.name,
            "metrics_url": target.metrics_url,
            "environment": target.environment,
            "last_status": target.last_status,
            "last_latency_ms": target.last_latency_ms,
            "last_error": target.last_error,
        }
    finally:
        session.close()


@router.post("/{target_id}/test")
def test_external_target(target_id: int):
    """Test-scrape a registered deployed website's Prometheus /metrics endpoint."""
    session = SessionLocal()
    try:
        target = session.query(ExternalTarget).filter(ExternalTarget.id == target_id).first()
        if not target:
            raise HTTPException(status_code=404, detail="External target not found")

        collector = ExternalWebsiteCollector()
        try:
            res = collector.scrape_target(target)
            target.last_status = res["status"]
            target.last_latency_ms = res["latency_ms"]
            target.last_scraped_at = datetime.now(timezone.utc)
            target.last_error = res["error"]
            session.commit()
            return {"target": target.name, "success": True, "result": res}
        except Exception as exc:
            target.last_status = "down"
            target.last_scraped_at = datetime.now(timezone.utc)
            target.last_error = str(exc)
            session.commit()
            return {"target": target.name, "success": False, "error": str(exc)}
    finally:
        session.close()


@router.delete("/{target_id}")
def delete_external_target(target_id: int):
    """Remove a deployed website from AutoHeal and Prometheus discovery."""
    session = SessionLocal()
    try:
        target = session.query(ExternalTarget).filter(ExternalTarget.id == target_id).first()
        if not target:
            raise HTTPException(status_code=404, detail="External target not found")

        session.delete(target)
        session.commit()
        ExternalWebsiteCollector.sync_prometheus_file_sd(session)
        return {"deleted": True, "id": target_id}
    finally:
        session.close()
