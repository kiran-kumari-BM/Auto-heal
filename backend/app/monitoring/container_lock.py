
import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError

from app.database.models import ContainerRecoveryLock


class ContainerLockManager:
    """Database-enforced container recovery lock with lease expiry and stale-lock reconciliation."""

    def acquire(
        self,
        session,
        container_id: str,
        container_name: str,
        approval_request_id: int,
        timeout_seconds: int = 120,
    ) -> str:
        """
        Atomically acquire a recovery lock for container_id.
        Reconciles stale (expired) locks first.
        Returns a unique lock_token on success.
        Raises ValueError if an active, unexpired lock is already held.
        """
        now = datetime.now(timezone.utc)

        # 1. Stale-lock reconciliation: clear expired locks for this container
        session.query(ContainerRecoveryLock).filter(
            ContainerRecoveryLock.container_id == container_id,
            ContainerRecoveryLock.expires_at <= now,
        ).delete(synchronize_session=False)
        session.commit()

        # 2. Attempt atomic insertion of new lock
        token = uuid.uuid4().hex
        expires_at = now + timedelta(seconds=timeout_seconds)

        lock = ContainerRecoveryLock(
            container_id=container_id,
            container_name=container_name,
            approval_request_id=approval_request_id,
            lock_token=token,
            locked_at=now,
            expires_at=expires_at,
        )

        try:
            session.add(lock)
            session.commit()
            return token
        except IntegrityError:
            session.rollback()
            # An active, unexpired lock exists
            existing = (
                session.query(ContainerRecoveryLock)
                .filter(ContainerRecoveryLock.container_id == container_id)
                .first()
            )
            remaining = 0
            if existing and existing.expires_at:
                exp = (
                    existing.expires_at.replace(tzinfo=timezone.utc)
                    if existing.expires_at.tzinfo is None
                    else existing.expires_at
                )
                remaining = max(0, int((exp - now).total_seconds()))

            holder_info = (
                f"approval #{existing.approval_request_id}"
                if existing
                else "unknown"
            )
            raise ValueError(
                f"Container '{container_name}' is currently locked by an active recovery "
                f"({holder_info}). Lease expires in {remaining}s."
            )

    def release(self, session, container_id: str, lock_token: str) -> bool:
        """
        Release the lock only if the token matches.
        Guarantees that an expired lock re-acquired by another process is not released.
        """
        if not lock_token:
            return False

        try:
            deleted = (
                session.query(ContainerRecoveryLock)
                .filter(
                    ContainerRecoveryLock.container_id == container_id,
                    ContainerRecoveryLock.lock_token == lock_token,
                )
                .delete(synchronize_session=False)
            )
            session.commit()
            return deleted > 0
        except Exception:
            session.rollback()
            return False
