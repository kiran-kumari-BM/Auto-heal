# AutoHeal Security & Concurrency Architecture

## 1. Safety Principles

AutoHeal implements enterprise-grade safety controls to guarantee that autonomous self-healing never exacerbates production outages or touches unauthorized services.

```
+-----------------------------------------------------------------------------------+
|                        AutoHeal Execution Defense Layers                           |
|                                                                                   |
|  1. Pre-Flight Approval Gate      ---> [Must be 'approved', single-use]          |
|  2. Atomic Conditional Claim      ---> [Transition approved -> executing]         |
|  3. Concurrency Lock Engine       ---> [Unique DB lock with 60s lease timeout]    |
|  4. Project Scoping Boundary      ---> [Strict whitelist: autoheal project only]  |
|  5. Rate Limiting & Cooldown      ---> [300s window & attempt budget limits]      |
|  6. Post-Restart Health Check     ---> [Active HTTP verification on port 8001]    |
|  7. Tamper-Evident Audit Trail    ---> [Append-only events, no delete/update APIs]|
+-----------------------------------------------------------------------------------+
```

---

## 2. Specific Security Safeguards

### 2.1 Atomic Single-Use Approval Claim
- Traditional systems suffer from race conditions when two background workers or operator web requests attempt to execute the same approved remediation simultaneously.
- AutoHeal executes an atomic conditional database transition:
  ```python
  updated = (
      session.query(ApprovalRequest)
      .filter(
          ApprovalRequest.id == approval_request_id,
          ApprovalRequest.status == "approved"
      )
      .update({"status": "executing"})
  )
  session.commit()
  ```
- If two requests arrive concurrently, only one acquires `updated == 1`. The second request fails immediately and returns `HTTP 409 Conflict`.
- Once an approval enters a terminal state (`executed` or `failed`), it can **never** be re-executed.

### 2.2 Container-Level Database Locking
- Different incidents or approval requests on the same container could attempt concurrent recovery.
- AutoHeal creates a lease-backed row in `container_recovery_locks`:
  - Enforced by a database **UNIQUE index** on `container_id`.
  - Stale-lock reconciliation: If a previous worker process died mid-flight, locks older than `timeout_seconds` (default 60s) are automatically identified and cleaned up.
  - Active locks prevent any second recovery on the target until the running recovery completes and releases the lock.

### 2.3 Project Boundary & Container Isolation
- AutoHeal strictly validates that any target container belongs to the pre-authorized Docker Compose project:
  ```python
  labels = container.labels or {}
  project = labels.get("com.docker.compose.project")
  if project != AUTHORIZED_PROJECT:
      raise ValueError(f"Container is outside the authorized project: {project}")
  ```
- **Strict Protection:** Production services like RideNow PostgreSQL (`ridenow-postgres`) and Redis (`ridenow-redis`) belong to project `ridenow`. They are strictly non-targetable by AutoHeal and cannot be modified or restarted under any circumstances.

### 2.4 Cooldown Enforcement & Flapping Prevention
- To prevent cascading restart loops on containers experiencing underlying bugs (e.g. bad database credentials, broken migration):
  - AutoHeal queries completed and in-flight recovery attempts within the cooldown window (default: 300 seconds).
  - If a container was restarted within the cooldown window, subsequent recovery is rejected:
    ```
    ValueError: Recovery cooldown active for autoheal-target. 248 seconds remaining.
    ```
  - Maximum attempt budget (default: 3 attempts) is strictly enforced.

### 2.5 Failure Persistence
- AutoHeal never loses error records through database transaction rollbacks.
- Pre-flight rejections (e.g. cooldown active, container locked) are persisted to `AuditEvent`.
- Execution failures (e.g. Docker restart error, post-restart health check failure) are permanently saved to `RecoveryResult` and `AuditEvent` before raising exceptions.

### 2.6 Socket Isolation
- Docker socket (`/var/run/docker.sock`) is accessed strictly by backend Python adapters on the server side.
- The frontend React client communicates purely over REST/JSON with FastAPI. The Docker socket is never exposed to the browser or network.

### 2.7 Append-Only Audit Integrity
- The `audit_events` table contains tamper-evident operational history.
- The FastAPI application intentionally does **not** expose any `PUT`, `PATCH`, or `DELETE` endpoints for audit events. Historical audit logs cannot be edited or pruned via the API.
