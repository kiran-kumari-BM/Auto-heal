
import docker
from docker.errors import DockerException, NotFound


class DockerLogReader:
    """Read a bounded number of recent logs from a Docker container."""

    KEYWORDS = (
        "error",
        "exception",
        "failed",
        "failure",
        "timeout",
        "connection refused",
        "out of memory",
        "oom",
        "killed",
    )

    def __init__(self):
        self.client = docker.from_env()
        self.client.ping()

    def get_error_logs(self, container_id: str, tail: int = 100):
        try:
            container = self.client.containers.get(container_id)

            raw_logs = container.logs(
                stdout=True,
                stderr=True,
                tail=min(tail, 100),
                timestamps=True,
            )

            lines = raw_logs.decode(
                "utf-8",
                errors="replace",
            ).splitlines()

            matching = [
                line[:1000]
                for line in lines
                if any(
                    keyword in line.lower()
                    for keyword in self.KEYWORDS
                )
            ]

            return {
                "available": True,
                "lines_scanned": len(lines),
                "matching_lines": matching[-20:],
            }

        except (DockerException, NotFound) as exc:
            return {
                "available": False,
                "error": str(exc),
                "matching_lines": [],
            }

    def close(self):
        self.client.close()
