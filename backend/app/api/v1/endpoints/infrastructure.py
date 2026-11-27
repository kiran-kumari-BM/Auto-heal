from fastapi import APIRouter, HTTPException

from app.adapters.docker.discovery import DockerDiscovery
from app.monitoring.topology_service import topology_service

router = APIRouter(
    prefix="/infrastructure",
    tags=["Infrastructure & Topology"],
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
        raise HTTPException(status_code=503, detail=str(exc)) from exc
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
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        if discovery:
            discovery.close()


@router.get("/topology")
def get_infrastructure_topology():
    """
    Returns verified infrastructure relationship graph:
    Distinguishes confirmed Compose dependencies from shared network memberships.
    Highlights critical protected services (e.g. Postgres, Redis).
    """
    try:
        return topology_service.get_topology()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate topology: {exc}")


@router.get("/blast-radius/{container_name}")
def get_blast_radius(container_name: str):
    """
    Evaluates exact potential blast radius if a container is restarted or recovered.
    Identifies direct dependents, project peers, and protected critical infrastructure.
    """
    try:
        return topology_service.calculate_blast_radius(container_name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to evaluate blast radius: {exc}")
