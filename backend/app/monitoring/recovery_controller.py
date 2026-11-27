
import json
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.error import URLError
from urllib.request import urlopen

import docker
from docker.errors import DockerException, NotFound

from app.database.models import (
    ApprovalRequest,
    AuditEvent,
    Incident,
    RecoveryPolicy,
    RecoveryResult,
)
from app.monitoring.approval_service import ApprovalService
from app.monitoring.container_lock import ContainerLockManager

ALLOWED_ACTIONS = {"restart_container"}

# Strictly scoped to the dedicated AutoHeal test service.
AUTHORIZED_COMPOSE_PROJECT = "autoheal"
AUTHORIZED_COMPOSE_SERVICE = "target-service"
HEALTHCHECK_CONTAINER_PORT = "8001/tcp"


class RecoveryController:

    def _record_audit_event(
        self,
        session,
        event_type: str,
        resource_type: str,
        resource_id: str,
        actor: str,
        details: dict,
    ) -> None:
        """Persist an audit event safely without rolling back other transactions."""
        try:
            event = AuditEvent(
                event_type=event_type,
                resource_type=resource_type,
                resource_id=str(resource_id),
                actor=actor,
                details=json.dumps(details),
                timestamp=datetime.now(timezone.utc),
            )
            session.add(event)
            session.commit()
        except Exception:
            session.rollback()

    def _health_check(self, container) -> str:
        """Check the dedicated target service through its published port."""
        try:
            container.reload()
        except Exception:
            return "unreachable"

        port_bindings = (
            container.attrs.get("NetworkSettings", {})
            .get("Ports", {})
            .get(HEALTHCHECK_CONTAINER_PORT)
        )

        if not port_bindings:
            return "unreachable"

        host_port = port_bindings[0].get("HostPort")

        if not host_port:
            return "unreachable"

        url = f"http://127.0.0.1:{host_port}/health"

        # Check for simulated recovery failure in demo mode
        if os.path.exists("/tmp/autoheal_demo_recovery_failure.flag"):
            return "unhealthy"

        try:
            with urlopen(url, timeout=3) as response:
                if response.status != 200:
                    return "unhealthy"

                payload = json.loads(response.read().decode("utf-8"))

                if payload.get("status") == "healthy":
                    return "healthy"

                return "unhealthy"

        except (URLError, TimeoutError, OSError, ValueError):
            return "unreachable"

    def _wait_for_health(
        self,
        container,
        attempts: int = 15,
        interval: float = 2.0,
    ) -> str:
        """Wait for the application to become healthy after restart."""
        for _ in range(attempts):
            try:
                container.reload()

                if container.status == "running":
                    health = self._health_check(container)

                    if health == "healthy":
                        return "healthy"

            except DockerException:
                pass

            if interval > 0:
                time.sleep(interval)

        return "unhealthy"

    def execute(
        self,
        session,
        approval_request_id: int,
        health_check_attempts: int = 15,
        health_check_interval: float = 2.0,
    ) -> dict:
        client = None
        result = None
        lock_token = None
        lock_manager = ContainerLockManager()
        approval_service = ApprovalService()

        # 1. Atomic conditional acquisition: approved -> executing (Single-use guarantee)
        approval = approval_service.acquire_for_execution(
            session=session,
            approval_request_id=approval_request_id,
        )

        try:
            # 2. Verify requested action is allowed
            if approval.action not in ALLOWED_ACTIONS:
                reason = "Action is not in the recovery allowlist."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            # 3. Verify the incident
            incident = (
                session.query(Incident)
                .filter(Incident.id == approval.incident_id)
                .first()
            )

            if incident is None or incident.status != "open":
                reason = "Incident does not exist or is not open."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            if (
                incident.container_id != approval.container_id
                or incident.container_name != approval.container_name
            ):
                reason = "Approval and incident container details differ."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            # 4. Revalidate the original policy
            policy = (
                session.query(RecoveryPolicy)
                .filter(RecoveryPolicy.id == approval.policy_id)
                .first()
            )

            if (
                policy is None
                or not policy.enabled
                or policy.action != approval.action
                or not policy.requires_approval
            ):
                reason = "Original recovery policy is no longer valid."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            if "=" not in policy.target_label:
                reason = "Recovery policy target label is invalid."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            label_key, expected_value = policy.target_label.split("=", 1)

            # 5. Acquire container recovery lock (cross-approval concurrency guard)
            try:
                lock_token = lock_manager.acquire(
                    session=session,
                    container_id=approval.container_id,
                    container_name=approval.container_name,
                    approval_request_id=approval.id,
                    timeout_seconds=120,
                )
            except ValueError as lock_exc:
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": str(lock_exc)},
                )
                # Revert back to approved so it can be executed when current recovery releases
                approval_service.revert_to_approved(session, approval.id)
                raise

            # 6. Docker pre-flight verification & scoping
            try:
                client = docker.from_env()
                client.ping()

                container = client.containers.get(approval.container_id)
                container.reload()
            except Exception as exc:
                reason = f"Docker container access failed: {exc}"
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason) from exc

            labels = container.labels or {}

            if container.id != approval.container_id:
                reason = "Docker container ID mismatch."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            if container.name != approval.container_name:
                reason = "Docker container name mismatch."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            if labels.get("com.docker.compose.project") != AUTHORIZED_COMPOSE_PROJECT:
                reason = "Container is outside the authorized AutoHeal project."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            if labels.get("com.docker.compose.service") != AUTHORIZED_COMPOSE_SERVICE:
                reason = "Container is not the authorized test service."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            if labels.get(label_key) != expected_value:
                reason = "Container no longer matches the recovery policy."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            if container.status != "running":
                reason = "Container must be running before this recovery test."
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={"approval_id": approval.id, "reason": reason},
                )
                approval_service.mark_failed(session, approval.id)
                raise ValueError(reason)

            # 7. Cooldown and attempt limits (normalized to UTC)
            now = datetime.now(timezone.utc)
            cooldown_seconds = policy.cooldown_seconds or 300
            cooldown_start = now - timedelta(seconds=cooldown_seconds)

            recent_attempts_all = (
                session.query(RecoveryResult)
                .filter(
                    RecoveryResult.container_id == container.id,
                    RecoveryResult.action == approval.action,
                )
                .order_by(RecoveryResult.started_at.desc())
                .all()
            )

            recent_in_window = []
            for attempt in recent_attempts_all:
                att_time = attempt.started_at
                if att_time is not None:
                    if att_time.tzinfo is None:
                        att_time = att_time.replace(tzinfo=timezone.utc)
                    if att_time >= cooldown_start:
                        recent_in_window.append(attempt)

            if len(recent_in_window) >= policy.max_attempts:
                most_recent = recent_in_window[0]
                t_rec = most_recent.started_at
                if t_rec.tzinfo is None:
                    t_rec = t_rec.replace(tzinfo=timezone.utc)
                elapsed = (now - t_rec).total_seconds()
                remaining = max(0, int(cooldown_seconds - elapsed))

                reason = (
                    f"Recovery cooldown active: {len(recent_in_window)}/{policy.max_attempts} "
                    f"attempts used within {cooldown_seconds}s window. Try again in {remaining}s."
                )
                self._record_audit_event(
                    session=session,
                    event_type="recovery_rejected",
                    resource_type="approval_request",
                    resource_id=str(approval.id),
                    actor="autoheal-recovery-controller",
                    details={
                        "approval_id": approval.id,
                        "reason": reason,
                        "remaining_cooldown_seconds": remaining,
                    },
                )
                # Revert to approved since cooldown is a temporary rate window
                approval_service.revert_to_approved(session, approval.id)
                raise ValueError(reason)

            # 8. Record actual recovery attempt start
            health_before = self._health_check(container)

            result = RecoveryResult(
                approval_request_id=approval.id,
                incident_id=incident.id,
                container_id=container.id,
                container_name=container.name,
                action=approval.action,
                status="started",
                started_at=now,
                health_before=health_before,
            )

            session.add(result)
            session.commit()
            session.refresh(result)

            self._record_audit_event(
                session=session,
                event_type="recovery_started",
                resource_type="recovery_result",
                resource_id=str(result.id),
                actor="autoheal-recovery-controller",
                details={
                    "approval_id": approval.id,
                    "container_name": container.name,
                    "action": approval.action,
                    "health_before": health_before,
                },
            )

            # 9. Execute Docker restart
            try:
                container.restart(timeout=10)
            except Exception as restart_exc:
                completed_at = datetime.now(timezone.utc)
                result.status = "failed"
                result.completed_at = completed_at
                result.error_message = f"Docker restart failed: {restart_exc}"
                session.commit()

                approval_service.mark_failed(session, approval.id)

                self._record_audit_event(
                    session=session,
                    event_type="recovery_failed",
                    resource_type="recovery_result",
                    resource_id=str(result.id),
                    actor="autoheal-recovery-controller",
                    details={
                        "approval_id": approval.id,
                        "container_name": container.name,
                        "error": str(restart_exc)[:1000],
                    },
                )
                raise ValueError(result.error_message) from restart_exc

            # 10. Verify application health
            health_after = self._wait_for_health(
                container,
                attempts=health_check_attempts,
                interval=health_check_interval,
            )

            result.completed_at = datetime.now(timezone.utc)
            result.health_after = health_after

            if health_after == "healthy":
                result.status = "succeeded"
                approval_service.mark_executed(session, approval.id)
                incident.status = "resolved"
                incident.resolved_at = datetime.now(timezone.utc)
                incident.resolution_reason = (
                    "Resolved via successful recovery execution and verified container health."
                )
                incident.last_seen = datetime.now(timezone.utc)
                session.commit()

                event_type = "recovery_succeeded"
                message = "Container restarted and application health verified."
            else:
                result.status = "failed"
                result.error_message = (
                    "Container restarted, but application health verification failed."
                )
                approval_service.mark_failed(session, approval.id)
                # Incident remains open
                session.commit()

                event_type = "recovery_failed"
                message = result.error_message

            self._record_audit_event(
                session=session,
                event_type=event_type,
                resource_type="recovery_result",
                resource_id=str(result.id),
                actor="autoheal-recovery-controller",
                details={
                    "approval_id": approval.id,
                    "container_name": approval.container_name,
                    "health_after": health_after,
                    "status": result.status,
                },
            )

            return {
                "recovery_result_id": result.id,
                "approval_id": approval.id,
                "container_name": result.container_name,
                "action": result.action,
                "status": result.status,
                "health_before": result.health_before,
                "health_after": result.health_after,
                "message": message,
            }

        finally:
            if lock_token:
                lock_manager.release(session, approval.container_id, lock_token)
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
