# AutoHeal API Reference Manual

All endpoints run on the FastAPI Control Plane at `http://127.0.0.1:8000` under the `/api/v1` namespace.

---

## 1. System & Health

### `GET /health`
Returns control plane operational health.
```json
{
  "status": "healthy",
  "service": "AutoHeal Control Plane"
}
```

---

## 2. Infrastructure Discovery

### `GET /api/v1/infrastructure/summary`
Returns high-level container fleet statistics.
```json
{
  "total": 8,
  "running": 3,
  "not_running": 5
}
```

### `GET /api/v1/infrastructure/containers`
Returns detailed discovery metadata for all containers on host Docker daemon.
- **Fields:** `id`, `name`, `image`, `status`, `running`, `compose_project`, `compose_service`, `networks`.

---

## 3. Real-Time Telemetry

### `GET /api/v1/telemetry/snapshot`
Returns the most recent metrics snapshot for all running containers.
- **Fields:** `cpu_percent`, `memory_usage_bytes`, `memory_limit_bytes`, `memory_percent`, `network_rx_bps`, `network_tx_bps`, `disk_read_bps`, `disk_write_bps`, `restart_count`, `uptime_seconds`, `container_state`.

### `GET /api/v1/telemetry/history`
Query timeseries telemetry with filtering.
- **Query Parameters:**
  - `container_name` (string, optional): Container name filter.
  - `minutes` (integer, default: 60, max: 10080): Historical window in minutes.
  - `limit` (integer, default: 500, max: 5000): Maximum records returned.

---

## 4. Incident Management & Diagnosis

### `GET /api/v1/incidents/`
List incidents with lifecycle filtering.
- **Query Parameters:**
  - `status` (string, default: "open", options: `open`, `resolved`, `all`).
  - `limit` (integer, default: 100, max: 500).

### `GET /api/v1/incidents/{incident_id}/diagnosis`
Automated multimodal root cause analysis for a specific incident.
- **Response Fields:**
  - `incident_id`: int
  - `container_name`: string
  - `metric_name`: string
  - `severity`: string
  - `diagnosis`: string (e.g. "Sustained CPU pressure")
  - `confidence`: string (`low`, `medium`, `high`)
  - `evidence`: string[] (metric summaries)
  - `possible_causes`: string[]
  - `log_evidence`: `{ available: bool, lines_scanned: int, matching_lines: string[] }`
  - `limitations`: string[]

---

## 5. Recovery Approvals & Safe Execution

### `POST /api/v1/approvals/request/{incident_id}`
Request human approval for self-healing recovery.
- **Request Body:**
  ```json
  { "action": "restart_container" }
  ```

### `GET /api/v1/approvals/`
List approval requests.
- **Query Parameters:**
  - `status` (string, default: "pending", options: `all`, `pending`, `approved`, `rejected`, `executed`, `failed`).
  - `limit` (integer, default: 100).

### `POST /api/v1/approvals/{request_id}/decision`
Authorize or reject an approval request.
- **Request Body:**
  ```json
  {
    "decision": "approved", // or "rejected"
    "reason": "Authorized by SRE Operator"
  }
  ```

### `POST /api/v1/approvals/{request_id}/execute`
Atomically execute an approved recovery action.
- **Safeguards Enforced:**
  - Atomic single-use claim (`approved` -> `executing`). Replay returns `HTTP 409 Conflict`.
  - Database container lock acquisition (`container_recovery_locks`).
  - Authorized project boundary check (`autoheal` only).
  - Cooldown timer check (300s window).
  - Attempt budget check (max 3).
  - Docker container restart.
  - Application health check (`/health` on port 8001).
- **Response:**
  ```json
  {
    "recovery_result_id": 1,
    "approval_id": 2,
    "container_name": "autoheal-target",
    "action": "restart_container",
    "status": "succeeded",
    "health_before": "healthy",
    "health_after": "healthy",
    "message": "Container restarted and application health verified."
  }
  ```

---

## 6. Recovery History & Audit Trail

### `GET /api/v1/recovery/results`
Query historical recovery execution results.
- **Query Parameters:** `container_name`, `incident_id`, `status`, `limit`, `offset`.

### `GET /api/v1/audit/events`
Append-only immutable audit trail.
- **Query Parameters:** `event_type`, `resource_type`, `resource_id`, `from_date`, `to_date`, `limit`, `offset`.

### `GET /api/v1/policies/`
List active recovery policies (read-only).

---

## 7. Demo Lab Endpoints

### `GET /api/v1/demo/scenarios`
List pre-configured demonstration scenarios.

### `GET /api/v1/demo/status`
Retrieve target container state, telemetry, active incident, and scenario status.

### `POST /api/v1/demo/scenarios/{scenario_id}/start`
Trigger bounded fault scenario (`high_cpu`, `high_memory`, `app_health_failure`, `recovery_failure`).

### `POST /api/v1/demo/reset`
Reset all active fault simulations on `autoheal-target`.
