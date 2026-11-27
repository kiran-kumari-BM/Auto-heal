
from fastapi import APIRouter, HTTPException

from app.adapters.docker.discovery import DockerDiscovery

router = APIRouter(
    prefix="/infrastructure",
    tags=["Infrastructure"],
)


@router.get("/containers")
def get_containers():
    discovery = None

    try:
        discovery = DockerDiscovery()
        containers = discovery.discover_containers()

        return {
            "total": len(containers),
            "containers": containers,
        }

    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    finally:
        if discovery:
            discovery.close()


@router.get("/summary")
def get_summary():
    discovery = None

    try:
        discovery = DockerDiscovery()
        containers = discovery.discover_containers()

        running = sum(c["running"] for c in containers)

        return {
            "total": len(containers),
            "running": running,
            "not_running": len(containers) - running,
        }

    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    finally:
        if discovery:
            discovery.close()
