import logging
from typing import Any, Dict, List, Optional

import docker
from docker.errors import DockerException

from app.adapters.docker.discovery import DockerDiscovery

logger = logging.getLogger("autoheal.topology")

CRITICAL_SERVICE_KEYWORDS = {"postgres", "postgresql", "redis", "mysql", "mariadb", "mongo", "database", "db"}
AUTHORIZED_PROJECT = "autoheal"
AUTHORIZED_SERVICE = "target-service"


class TopologyService:
    """
    Constructs an infrastructure relationship topology and blast-radius evaluation
    using only relationships that can be verified from Docker Engine metadata.
    Distinguishes confirmed Compose dependencies from shared network connectivity.
    """

    def __init__(self) -> None:
        pass

    def get_topology(self) -> Dict[str, Any]:
        """
        Discovers all containers and builds an authentic infrastructure dependency graph.
        Never infers application dependency solely from shared network membership.
        """
        discovery = DockerDiscovery()
        try:
            containers = discovery.discover_containers()
        finally:
            discovery.close()

        nodes: List[Dict[str, Any]] = []
        relationships: List[Dict[str, Any]] = []

        container_by_service: Dict[str, str] = {}
        container_by_id: Dict[str, Dict[str, Any]] = {}

        for c in containers:
            c_name = c["name"]
            c_id = c["id"]
            proj = c.get("compose_project")
            svc = c.get("compose_service")
            is_critical = any(kw in c_name.lower() or (svc and kw in svc.lower()) for kw in CRITICAL_SERVICE_KEYWORDS)

            is_authorized = (proj == AUTHORIZED_PROJECT and svc == AUTHORIZED_SERVICE)

            node_data = {
                "id": c_id[:12],
                "full_id": c_id,
                "name": c_name,
                "image": c.get("image"),
                "status": c.get("status"),
                "running": c.get("running", False),
                "compose_project": proj,
                "compose_service": svc,
                "networks": list(c.get("networks", {}).keys()),
                "is_critical": is_critical,
                "critical_reason": "Core persistent database or cache - recovery mutations strictly forbidden" if is_critical else None,
                "is_authorized_target": is_authorized,
            }
            nodes.append(node_data)
            container_by_id[c_id] = node_data

            if svc:
                # Key by service name within project or globally
                container_by_service[f"{proj}:{svc}" if proj else svc] = c_name
                container_by_service[svc] = c_name

        # Establish confirmed relationships
        # 1. Compose Project Membership
        for i, node_a in enumerate(nodes):
            for j, node_b in enumerate(nodes):
                if i >= j:
                    continue

                # Same Compose Project (Confirmed relationship)
                if node_a["compose_project"] and node_b["compose_project"] and node_a["compose_project"] == node_b["compose_project"]:
                    relationships.append({
                        "source": node_a["name"],
                        "target": node_b["name"],
                        "type": "compose_project",
                        "confidence": "confirmed",
                        "label": f"Compose Project '{node_a['compose_project']}'",
                        "description": f"Both containers are defined within the same Docker Compose project: {node_a['compose_project']}",
                    })

                # Shared Docker Network Membership (Network only, NOT application dependency)
                shared_nets = set(node_a["networks"]).intersection(set(node_b["networks"]))
                if shared_nets:
                    relationships.append({
                        "source": node_a["name"],
                        "target": node_b["name"],
                        "type": "docker_network",
                        "confidence": "unknown_application_dependency",
                        "label": f"Shared Network: {', '.join(shared_nets)}",
                        "description": (
                            f"Containers share Docker network ({', '.join(shared_nets)}). "
                            "Network connectivity exists, but application-level dependency is UNKNOWN and UNVERIFIED."
                        ),
                    })

        # 2. Confirmed depends_on relationships from Docker Labels
        try:
            client = docker.from_env()
            for container in client.containers.list(all=True):
                labels = container.labels or {}
                depends_on_raw = labels.get("com.docker.compose.depends_on", "")
                if depends_on_raw:
                    # Format: "target-service:service_started:false,db:service_healthy:false"
                    for dep_entry in depends_on_raw.split(","):
                        parts = dep_entry.split(":")
                        dep_svc = parts[0].strip()
                        if dep_svc:
                            target_cname = container_by_service.get(dep_svc)
                            if target_cname and target_cname != container.name:
                                relationships.append({
                                    "source": container.name,
                                    "target": target_cname,
                                    "type": "explicit_dependency",
                                    "confidence": "confirmed",
                                    "label": f"depends_on ({dep_svc})",
                                    "description": f"{container.name} explicitly declares a Compose dependency on {target_cname} ({dep_svc})",
                                })
            client.close()
        except Exception as exc:
            logger.debug("Could not inspect raw depends_on labels: %s", exc)

        return {
            "total_nodes": len(nodes),
            "nodes": nodes,
            "relationships": relationships,
            "timestamp": discovery.discover_containers()[0]["discovered_at"] if containers else None,
        }

    def calculate_blast_radius(self, container_name: str) -> Dict[str, Any]:
        """
        Calculates the exact blast radius if a container is restarted or recovered.
        Categorizes direct dependents, project peers, shared network members, and critical services.
        """
        topology = self.get_topology()
        nodes = topology["nodes"]
        relationships = topology["relationships"]

        target_node = next((n for n in nodes if n["name"] == container_name), None)
        if not target_node:
            return {
                "container_name": container_name,
                "error": f"Container '{container_name}' not found in discovered topology.",
                "risk_level": "UNKNOWN",
                "direct_dependents": [],
                "project_peers": [],
                "shared_network_peers": [],
                "critical_services_in_environment": [],
            }

        direct_dependents: List[Dict[str, Any]] = []
        project_peers: List[Dict[str, Any]] = []
        shared_network_peers: List[Dict[str, Any]] = []
        critical_services: List[Dict[str, Any]] = []

        # Find direct dependents (services that depend on target)
        for rel in relationships:
            if rel["type"] == "explicit_dependency" and rel["target"] == container_name:
                dep_node = next((n for n in nodes if n["name"] == rel["source"]), None)
                if dep_node:
                    direct_dependents.append({
                        "name": dep_node["name"],
                        "compose_service": dep_node.get("compose_service"),
                        "status": dep_node.get("status"),
                        "impact": "High: Upstream dependency will be temporarily unavailable during restart.",
                    })

        # Find project peers (same compose project)
        target_project = target_node.get("compose_project")
        if target_project:
            for n in nodes:
                if n["name"] != container_name and n.get("compose_project") == target_project:
                    project_peers.append({
                        "name": n["name"],
                        "compose_service": n.get("compose_service"),
                        "impact": "Low to Moderate: Same Compose project; direct in-flight RPCs may experience connection resets.",
                    })

        # Find shared network peers (network-only connection)
        target_nets = set(target_node.get("networks", []))
        for n in nodes:
            if n["name"] != container_name and n["name"] not in [p["name"] for p in project_peers]:
                overlap = target_nets.intersection(set(n.get("networks", [])))
                if overlap:
                    shared_network_peers.append({
                        "name": n["name"],
                        "shared_networks": list(overlap),
                        "dependency_status": "Unknown / Unverified Application Dependency",
                        "impact": "Negligible: Shares network bridge only. Application traffic dependency unconfirmed.",
                    })

        # Catalog critical services in the daemon environment
        for n in nodes:
            if n.get("is_critical"):
                critical_services.append({
                    "name": n["name"],
                    "service": n.get("compose_service"),
                    "project": n.get("compose_project"),
                    "status": "Isolated & Protected",
                    "reason": n.get("critical_reason"),
                })

        # Calculate overall risk level
        if target_node.get("is_critical"):
            risk_level = "CRITICAL"
        elif direct_dependents:
            risk_level = "HIGH"
        elif project_peers:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        return {
            "container_name": container_name,
            "container_id": target_node["id"],
            "compose_project": target_node.get("compose_project"),
            "compose_service": target_node.get("compose_service"),
            "is_authorized_target": target_node.get("is_authorized_target", False),
            "is_critical": target_node.get("is_critical", False),
            "risk_level": risk_level,
            "direct_dependents": direct_dependents,
            "project_peers": project_peers,
            "shared_network_peers": shared_network_peers,
            "critical_services_in_environment": critical_services,
            "summary": (
                f"Blast radius evaluation for '{container_name}': {len(direct_dependents)} direct dependent(s), "
                f"{len(project_peers)} project peer(s), {len(shared_network_peers)} shared network peer(s). "
                f"Risk Level: {risk_level}."
            ),
        }


topology_service = TopologyService()
