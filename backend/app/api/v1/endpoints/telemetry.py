
from fastapi import APIRouter, HTTPException

from app.adapters.docker.telemetry import DockerTelemetry

router = APIRouter(
    prefix="/telemetry",
    tags=["Telemetry"],
)


@router.get("/snapshot")
def get_telemetry_snapshot():
    collector = None

    try:
        collector = DockerTelemetry()
        results = collector.collect()

        successful = [
            item for item in results if "error" not in item
        ]

        failed = len(results) - len(successful)

        return {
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
        if collector:
            collector.close()
