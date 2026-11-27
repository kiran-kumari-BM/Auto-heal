from datetime import datetime, timezone
from typing import Any

import docker
from docker.errors import DockerException


class DockerDiscovery:
    """Read-only discovery of containers managed by Docker Engine."""

    def __init__(self) -> None:
        try:
            self.client = docker.from_env()
            self.client.ping()
        except DockerException as exc:
            raise RuntimeError(
                f"Unable to connect to Docker Engine: {exc}"
            ) from exc

    def discover_containers(self) -> list[dict[str, Any]]:
        """Discover running and stopped containers."""
        containers = self.client.containers.list(all=True)
        discovered = []

        for container in containers:
            container.reload()
            attrs = container.attrs
            config = attrs.get("Config") or {}
            state = attrs.get("State") or {}
            networks = (
                attrs.get("NetworkSettings", {}).get("Networks") or {}
            )
            labels = config.get("Labels") or {}

            discovered.append({
                "id": container.id,
                "name": container.name,
                "image": config.get("Image"),
                "status": state.get("Status"),
                "running": state.get("Running", False),
                "created_at": attrs.get("Created"),
                "discovered_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "compose_project": labels.get(
                    "com.docker.compose.project"
                ),
                "compose_service": labels.get(
                    "com.docker.compose.service"
                ),
                "networks": {
                    name: {
                        "ip_address": details.get("IPAddress"),
                        "network_id": details.get("NetworkID"),
                    }
                    for name, details in networks.items()
                },
            })

        return discovered

    def close(self) -> None:
        self.client.close()
