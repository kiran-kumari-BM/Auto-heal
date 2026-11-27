
import docker
from docker.errors import DockerException, NotFound

from app.database.models import RecoveryPolicy


# Only explicitly supported recovery actions are permitted.
ALLOWED_ACTIONS = {
    "restart_container",
}


class RecoveryPolicyEngine:
    def evaluate(
        self,
        session,
        container_id: str,
        requested_action: str,
    ) -> dict:
        """
        Evaluate whether a recovery action is permitted.

        This method NEVER executes a recovery action.
        """

        # 1. Validate the requested action.
        if requested_action not in ALLOWED_ACTIONS:
            return {
                "allowed": False,
                "requires_approval": True,
                "reason": "Requested action is not in the recovery allowlist.",
            }

        # 2. Retrieve the actual Docker container.
        client = None

        try:
            client = docker.from_env()
            client.ping()

            container = client.containers.get(container_id)
            container.reload()

            if container.status != "running":
                return {
                    "allowed": False,
                    "requires_approval": True,
                    "reason": "Container is not currently running.",
                }

            labels = container.labels or {}

        except NotFound:
            return {
                "allowed": False,
                "requires_approval": True,
                "reason": "Docker container was not found.",
            }

        except DockerException as exc:
            return {
                "allowed": False,
                "requires_approval": True,
                "reason": f"Docker inspection failed: {exc}",
            }

        finally:
            if client:
                client.close()

        # 3. Find enabled policies for this action.
        policies = (
            session.query(RecoveryPolicy)
            .filter(
                RecoveryPolicy.action == requested_action,
                RecoveryPolicy.enabled.is_(True),
            )
            .all()
        )

        if not policies:
            return {
                "allowed": False,
                "requires_approval": True,
                "reason": "No enabled recovery policy exists for this action.",
            }

        # 4. Verify explicit target labels.
        matching_policy = None

        for policy in policies:
            if "=" not in policy.target_label:
                continue

            label_key, expected_value = policy.target_label.split(
                "=", 1
            )

            if labels.get(label_key) == expected_value:
                matching_policy = policy
                break

        if matching_policy is None:
            return {
                "allowed": False,
                "requires_approval": True,
                "reason": (
                    "Container does not have the explicit recovery "
                    "authorization label required by an enabled policy."
                ),
            }

        # 5. Policy permits evaluation, not execution.
        return {
            "allowed": True,
            "requires_approval": matching_policy.requires_approval,
            "policy_id": matching_policy.id,
            "policy_name": matching_policy.policy_name,
            "action": matching_policy.action,
            "container_id": container.id,
            "container_name": container.name,
            "max_attempts": matching_policy.max_attempts,
            "cooldown_seconds": matching_policy.cooldown_seconds,
            "reason": (
                "Action is permitted by policy. "
                "Execution remains subject to approval."
                if matching_policy.requires_approval
                else "Action is permitted by policy."
            ),
        }
