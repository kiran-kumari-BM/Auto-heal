import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from app.adapters.docker.telemetry import DockerTelemetry
from app.adapters.prometheus.telemetry import PrometheusTelemetry

from app.api.v1.endpoints.analytics import router as analytics_router
from app.api.v1.endpoints.applications import router as applications_router
from app.api.v1.endpoints.approvals import router as approvals_router
from app.api.v1.endpoints.audit import router as audit_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.demo import router as demo_router
from app.api.v1.endpoints.diagnosis import router as diagnosis_router
from app.api.v1.endpoints.external_targets import router as external_targets_router
from app.api.v1.endpoints.history import router as history_router
from app.api.v1.endpoints.incidents import router as incidents_router
from app.api.v1.endpoints.infrastructure import router as infrastructure_router
from app.api.v1.endpoints.otlp import router as otlp_router
from app.api.v1.endpoints.policies import router as policies_router
from app.api.v1.endpoints.recovery import router as recovery_router
from app.api.v1.endpoints.telemetry import router as telemetry_router
from app.database.database import init_db
from app.monitoring.worker import TelemetryWorker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("autoheal")

tags_metadata = [
    {
        "name": "Infrastructure",
        "description": "Docker container discovery and summary inspection.",
    },
    {
        "name": "Telemetry",
        "description": "Real-time container metrics and resource statistics.",
    },
    {
        "name": "Telemetry History",
        "description": "Historical timeseries metrics and throughput rates.",
    },
    {
        "name": "Incidents",
        "description": "Lifecycle management of infrastructure anomaly incidents.",
    },
    {
        "name": "Root Cause Analysis",
        "description": "Automated incident diagnosis and root cause analysis.",
    },
    {
        "name": "Recovery Approvals",
        "description": "Human-in-the-loop approval workflows for self-healing actions.",
    },
    {
        "name": "Recovery Results",
        "description": "Historical audit of recovery execution attempts and outcomes.",
    },
    {
        "name": "Audit Log",
        "description": "Append-only, immutable audit trail of control plane actions.",
    },
    {
        "name": "System",
        "description": "AutoHeal platform health check and service status.",
    },
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize persistent telemetry storage and execute safe migrations.
    init_db()

    # Start one background monitoring worker.
    worker = TelemetryWorker(interval=10)
    worker_task = asyncio.create_task(worker.run())

    app.state.telemetry_worker = worker

    logger.info("AutoHeal telemetry monitoring started")

    try:
        yield
    finally:
        worker.stop()

        try:
            await asyncio.wait_for(worker_task, timeout=15)
        except asyncio.TimeoutError:
            worker_task.cancel()

            try:
                await worker_task
            except asyncio.CancelledError:
                pass

        logger.info("AutoHeal telemetry monitoring shut down")


app = FastAPI(
    title="AutoHeal",
    description="Autonomous Infrastructure Monitoring and Self-Healing Platform",
    version="0.2.0",
    openapi_tags=tags_metadata,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(infrastructure_router, prefix="/api/v1")
app.include_router(telemetry_router, prefix="/api/v1")
app.include_router(history_router, prefix="/api/v1")
app.include_router(incidents_router, prefix="/api/v1")
app.include_router(diagnosis_router, prefix="/api/v1")
app.include_router(approvals_router, prefix="/api/v1")
app.include_router(recovery_router, prefix="/api/v1")
app.include_router(audit_router, prefix="/api/v1")
app.include_router(policies_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(applications_router, prefix="/api/v1")
app.include_router(otlp_router, prefix="/api/v1")
app.include_router(external_targets_router, prefix="/api/v1")
app.include_router(demo_router, prefix="/api/v1/demo", tags=["Demo Lab"])


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": "AutoHeal Control Plane",
    }


@app.get("/metrics", response_class=PlainTextResponse, tags=["System"])
def prometheus_metrics():
    """
    Prometheus exporter endpoint exposing live container cgroup metrics
    so Prometheus can scrape all running host containers.
    """
    collector = None
    try:
        collector = DockerTelemetry()
        records = collector.collect()
        body = PrometheusTelemetry.format_prometheus_exposition(records)
        return PlainTextResponse(
            content=body,
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
    finally:
        if collector is not None:
            collector.close()
