
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.error import URLError
from urllib.request import urlopen

import docker
from docker.errors import DockerException, NotFound

from app.database.models import (
    ApprovalRequest,
    AuditEvent,
    ContainerRecoveryLock,
    Incident,
    RecoveryPolicy,
    RecoveryResult,
)
from app.monitoring.approval_service import ApprovalService
from app.monitoring.container_lock import ContainerLockManager
from app.monitoring.topology_service import topology_service

logger = logging.getLogger("autoheal.recovery")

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
        required_consecutive_healthy: int = 3,
    ) -> str:
        """
        Wait for sustained application health after restart.
        Requires consecutive healthy samples across the observation period
        so that temporary success is not mistaken for sustained recovery.
        """
        target_consecutive = min(required_consecutive_healthy, max(1, attempts))
        consecutive_healthy = 0

        for _ in range(attempts):
            try:
                container.reload()

                if container.status == "running":
                    health = self._health_check(container)

                    if health == "healthy":
                        consecutive_healthy += 1
                        if consecutive_healthy >= target_consecutive:
                            return "healthy"
                    else:
                        consecutive_healthy = 0

            except DockerException:
                consecutive_healthy = 0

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

    def preview(
        self,
        session,
        approval_request_id: Optional[int] = None,
        incident_id: Optional[int] = None,
        action: str = "restart_container",
    ) -> Dict[str, Any]:
        """
        Performs a comprehensive, non-mutating dry-run evaluation of a proposed recovery.
        Evaluates policy authorization, cooldown eligibility, container scope, concurrency
        locks, expected downtime, blast radius, and pre-flight safety checks.
        NEVER executes Docker actions or mutates database state.
        """
        approval: Optional[ApprovalRequest] = None
        incident: Optional[Incident] = None
        policy: Optional[RecoveryPolicy] = None

        container_id: Optional[str] = None
        container_name: Optional[str] = None
        proposed_action: str = action

        safety_checks: List[Dict[str, Any]] = []
        failed_reasons: List[str] = []

        # 1. Resolve Target Context
        if approval_request_id is not None:
            approval = (
                session.query(ApprovalRequest)
                .filter(ApprovalRequest.id == approval_request_id)
                .first()
            )
            if not approval:
                raise ValueError(f"Approval request #{approval_request_id} not found.")

            container_id = approval.container_id
            container_name = approval.container_name
            proposed_action = approval.action
            incident_id = approval.incident_id

            if approval.policy_id:
                policy = (
                    session.query(RecoveryPolicy)
                    .filter(RecoveryPolicy.id == approval.policy_id)
                    .first()
                )

        if incident_id is not None:
            incident = (
                session.query(Incident)
                .filter(Incident.id == incident_id)
                .first()
            )
            if incident and not container_id:
                container_id = incident.container_id
                container_name = incident.container_name

        if not policy and container_id:
            policy = (
                session.query(RecoveryPolicy)
                .filter(
                    RecoveryPolicy.action == proposed_action,
                    RecoveryPolicy.enabled == True,
                )
                .first()
            )

        # Safety Check 1: Action Allowlist
        action_allowed = proposed_action in ALLOWED_ACTIONS
        safety_checks.append({
            "name": "Action Allowlist",
            "status": "passed" if action_allowed else "failed",
            "details": (
                f"Action '{proposed_action}' is permitted by control plane allowlist."
                if action_allowed
                else f"Action '{proposed_action}' is forbidden."
            ),
        })
        if not action_allowed:
            failed_reasons.append(f"Action '{proposed_action}' is not in the recovery allowlist.")

        # Safety Check 2: Incident Status
        incident_valid = incident is not None and incident.status == "open"
        incident_details = (
            f"Incident #{incident.id} is active (status: {incident.status}, metric: {incident.metric_name})."
            if incident_valid
            else ("Incident does not exist or has already been resolved." if incident else "Incident not found.")
        )
        safety_checks.append({
            "name": "Incident Status",
            "status": "passed" if incident_valid else "failed",
            "details": incident_details,
        })
        if not incident_valid:
            failed_reasons.append("Incident does not exist or is not open.")

        # Safety Check 3: Policy Authorization
        policy_valid = policy is not None and policy.enabled and policy.action == proposed_action
        safety_checks.append({
            "name": "Policy Authorization",
            "status": "passed" if policy_valid else "failed",
            "details": (
                f"Policy '{policy.policy_name}' (ID: {policy.id}) authorizes '{proposed_action}'."
                if policy_valid
                else "No active, enabled policy authorizes this action for the target container."
            ),
        })
        if not policy_valid:
            failed_reasons.append("Recovery policy is missing, disabled, or does not authorize this action.")

        # Safety Check 4: Container Scope Validation (Read-only Docker metadata inspect)
        container_scoped = False
        container_running = False
        docker_inspect_details = "Container not inspected"
        try:
            client = docker.from_env()
            container = client.containers.get(container_id or container_name)
            container_running = (container.status == "running")
            labels = container.labels or {}

            is_project_match = (labels.get("com.docker.compose.project") == AUTHORIZED_COMPOSE_PROJECT)
            is_service_match = (labels.get("com.docker.compose.service") == AUTHORIZED_COMPOSE_SERVICE)

            container_scoped = is_project_match and is_service_match and container_running
            if container_scoped:
                docker_inspect_details = (
                    f"Verified: {container.name} is running in authorized project '{AUTHORIZED_COMPOSE_PROJECT}' "
                    f"(service '{AUTHORIZED_COMPOSE_SERVICE}')."
                )
            else:
                docker_inspect_details = (
                    f"Scope rejection: project='{labels.get('com.docker.compose.project')}', "
                    f"service='{labels.get('com.docker.compose.service')}', state='{container.status}'. "
                    f"Only {AUTHORIZED_COMPOSE_PROJECT}/{AUTHORIZED_COMPOSE_SERVICE} is authorized."
                )
            client.close()
        except Exception as exc:
            docker_inspect_details = f"Cannot inspect Docker container: {exc}"
            container_scoped = False

        safety_checks.append({
            "name": "Container Scope Validation",
            "status": "passed" if container_scoped else "failed",
            "details": docker_inspect_details,
        })
        if not container_scoped:
            failed_reasons.append(docker_inspect_details)

        # Safety Check 5: Container Concurrency Lock Check
        now = datetime.now(timezone.utc)
        active_lock = None
        if container_id:
            active_lock = (
                session.query(ContainerRecoveryLock)
                .filter(
                    ContainerRecoveryLock.container_id == container_id,
                    ContainerRecoveryLock.expires_at > now,
                )
                .first()
            )

        is_unlocked = (active_lock is None)
        lock_details = "Container is unlocked; ready to acquire recovery lease."
        if not is_unlocked:
            rem_lease = max(0, int((active_lock.expires_at - now).total_seconds()))
            lock_details = f"Container locked by approval #{active_lock.approval_request_id} ({rem_lease}s remaining)."
            failed_reasons.append(lock_details)

        safety_checks.append({
            "name": "Container Concurrency Lock",
            "status": "passed" if is_unlocked else "failed",
            "details": lock_details,
        })

        # Safety Check 6: Cooldown & Rate Limits
        cooldown_seconds = policy.cooldown_seconds if policy else 300
        max_attempts = policy.max_attempts if policy else 1
        cooldown_start = now - timedelta(seconds=cooldown_seconds)

        recent_attempts = []
        if container_id:
            all_attempts = (
                session.query(RecoveryResult)
                .filter(
                    RecoveryResult.container_id == container_id,
                    RecoveryResult.action == proposed_action,
                )
                .all()
            )
            for att in all_attempts:
                att_time = att.started_at
                if att_time is not None:
                    if att_time.tzinfo is None:
                        att_time = att_time.replace(tzinfo=timezone.utc)
                    if att_time >= cooldown_start:
                        recent_attempts.append(att)

        attempts_used = len(recent_attempts)
        limit_reached = attempts_used >= max_attempts
        remaining_cooldown = 0
        if limit_reached and recent_attempts:
            recent_attempts.sort(key=lambda x: x.started_at, reverse=True)
            most_rec = recent_attempts[0].started_at
            if most_rec.tzinfo is None:
                most_rec = most_rec.replace(tzinfo=timezone.utc)
            remaining_cooldown = max(0, int(cooldown_seconds - (now - most_rec).total_seconds()))

        cooldown_eligible = not limit_reached
        cooldown_details = (
            f"Within rate limits: {attempts_used}/{max_attempts} attempts used in {cooldown_seconds}s window."
            if cooldown_eligible
            else f"Cooldown active: {attempts_used}/{max_attempts} attempts used. Retry in {remaining_cooldown}s."
        )
        safety_checks.append({
            "name": "Cooldown & Rate Limits",
            "status": "passed" if cooldown_eligible else "failed",
            "details": cooldown_details,
        })
        if not cooldown_eligible:
            failed_reasons.append(cooldown_details)

        # Safety Check 7: Approval Status (if evaluating an existing approval)
        approval_status = approval.status if approval else "not_requested"
        if approval:
            is_ready_for_execution = (approval.status == "approved")
            app_status_display = "passed" if is_ready_for_execution else ("warning" if approval.status == "pending" else "failed")
            app_details = f"Approval #{approval.id} is approved by SRE operator; ready for execution." if is_ready_for_execution else f"Approval status is '{approval.status}'."
            safety_checks.append({
                "name": "Approval State",
                "status": app_status_display,
                "details": app_details,
            })
            if not is_ready_for_execution and approval.status != "pending":
                failed_reasons.append(f"Approval #{approval.id} has terminal status '{approval.status}' and cannot be re-executed.")

        # Compute Blast Radius (gracefully degrade if Docker Engine is unreachable)
        try:
            blast_radius = topology_service.calculate_blast_radius(container_name or "autoheal-target")
        except Exception as exc:
            logger.warning("Blast radius calculation failed (Docker unavailable?): %s", exc)
            blast_radius = {
                "container_name": container_name or "autoheal-target",
                "risk_level": "HIGH",
                "direct_dependents": [],
                "project_peers": [],
                "shared_network_peers": [],
                "critical_services_in_environment": [],
                "summary": f"Unable to compute live blast radius: {exc}",
            }

        can_execute = len(failed_reasons) == 0 and (approval is None or approval.status in ("approved", "pending"))

        explanation = (
            f"Recovery action '{proposed_action}' is fully authorized and safe to execute on {container_name}. "
            "All pre-flight safety gates have passed: action allowlist, policy authorization, scope validation, "
            "concurrency lock availability, and rate limits."
            if can_execute
            else f"Recovery action cannot be executed. Failed safety checks: {'; '.join(failed_reasons)}"
        )

        return {
            "incident_id": incident.id if incident else None,
            "target_container": container_name,
            "container_id": container_id[:12] if container_id else None,
            "proposed_recovery_action": proposed_action,
            "policy_authorization_result": "PERMITTED" if policy_valid else "REJECTED",
            "policy_name": policy.policy_name if policy else None,
            "required_approval_status": "REQUIRED" if (policy and policy.requires_approval) else "NOT_REQUIRED",
            "current_approval_status": approval_status,
            "cooldown_eligibility": {
                "eligible": cooldown_eligible,
                "remaining_cooldown_seconds": remaining_cooldown,
                "attempts_used": attempts_used,
                "max_attempts": max_attempts,
                "window_seconds": cooldown_seconds,
            },
            "container_scope_validation": {
                "authorized": container_scoped,
                "project": AUTHORIZED_COMPOSE_PROJECT,
                "service": AUTHORIZED_COMPOSE_SERVICE,
            },
            "expected_service_impact": "Temporary container termination and restart. Active TCP connections and in-flight HTTP requests will be interrupted. In-memory state will be refreshed.",
            "potential_downtime": "Estimated 3 to 8 seconds for container restart and 3 consecutive HTTP health checks.",
            "safety_checks": safety_checks,
            "can_execute": can_execute,
            "rejection_reason": failed_reasons[0] if failed_reasons else None,
            "all_rejection_reasons": failed_reasons,
            "explanation": explanation,
            "blast_radius": {
                "risk_level": blast_radius.get("risk_level", "LOW"),
                "direct_dependents": blast_radius.get("direct_dependents", []),
                "project_peers": blast_radius.get("project_peers", []),
                "shared_network_peers": blast_radius.get("shared_network_peers", []),
                "critical_services_in_environment": blast_radius.get("critical_services_in_environment", []),
            },
            "is_dry_run": True,
        }
