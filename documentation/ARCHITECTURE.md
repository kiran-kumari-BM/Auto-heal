# AutoHeal Architecture Specification

## 1. Overview & Vision
AutoHeal is an autonomous SRE control plane and closed-loop self-healing system designed for containerized microservice architectures. Traditional observability stacks (e.g. Datadog, Prometheus/Grafana) excel at alerting human on-call engineers when thresholds breach, but they do not actively remediate or safeguard recovery workflows. AutoHeal bridges this gap by marrying real-time telemetry observation with automated root-cause diagnosis, policy-governed human approval gates, atomic single-use recovery execution, and post-restart health verification.

```
+-----------------------------------------------------------------------------------+
|                              AutoHeal Control Plane                                |
|                                                                                   |
|  +-------------------+      +-------------------+      +-----------------------+  |
|  | Telemetry Worker  | ---> | Anomaly Detector  | ---> | Automated Root Cause  |  |
|  | (Docker cgroups)  |      | (N-sample sliding)|      | Diagnostic Engine     |  |
|  +-------------------+      +-------------------+      +-----------------------+  |
|           |                           |                            |              |
|           v                           v                            v              |
|  +-------------------+      +-------------------+      +-----------------------+  |
|  | Container Metrics |      | Incident Records  |      | Human Approval Gate   |  |
|  | (Network/Disk/CPU)|      | (Open/Resolved)   |      | (Single-Use Atomic)   |  |
|  +-------------------+      +-------------------+      +-----------------------+  |
|                                                                    |              |
|                                                                    v              |
|  +-------------------+      +-------------------+      +-----------------------+  |
|  | Verified Incident | <--- | Post-Check Health | <--- | Container Lock Engine |  |
|  | Auto-Resolution   |      | Verification (App)|      | & Docker Recovery     |  |
|  +-------------------+      +-------------------+      +-----------------------+  |
|           |                                                        |              |
|           +-----------------> Immutable Audit Trail <--------------+              |
+-----------------------------------------------------------------------------------+
```

---

## 2. Core Subsystems

### 2.1 Telemetry Collection Engine (`app.monitoring.worker`, `app.adapters.docker.telemetry`)
- Periodically samples Docker container cgroups (default interval: 10 seconds).
- Calculates delta-based ingress/egress network throughput (`Bps`) and disk read/write throughput (`Bps`).
- Incorporates counter-reset protections (handling container reboots or metric counter wrap-around) and time-gap guards (`dt > 300s => 0.0`).
- Captures restart counts, container states, memory usage bytes, and cgroup limits.

### 2.2 Anomaly Detector (`app.monitoring.detector`)
- Evaluates CPU and Memory utilization against configurable warning (80%) and critical (95%) thresholds.
- Requires $N$ consecutive abnormal samples (default: 3 samples) before creating an open incident, preventing false positives from transient workload spikes.
- Prevents duplicate incidents on the same container and metric.
- Automatically resolves open incidents after $M$ consecutive healthy samples (default: 3 samples < 80%), populating `resolved_at` and `resolution_reason`.

### 2.3 Automated Root Cause Diagnosis (`app.monitoring.diagnosis`)
- Multimodal diagnostic engine combining historical telemetry timeseries with recent Docker container logs (`DockerLogReader`).
- Analyzes average vs. peak CPU and memory ratios over a 10-minute historical window.
- Scans container stderr/stdout for matching exception keywords (e.g. `OOM`, `timeout`, `panic`, `error`).
- Assigns a calculated backend confidence tier (`LOW`, `MEDIUM`, `HIGH`).
- Identifies actionable remediation hypotheses and explicit diagnostic limitations.

### 2.4 Policy & Governance Engine (`app.monitoring.policy_engine`)
- Enforces strict recovery policy mapping (`com.docker.compose.service=target-service`).
- Restricts recovery actions to pre-approved types (`restart_container`).
- Guarantees human approval requirement (`requires_approval = True`).
- Validates recovery attempt budgets (e.g. max 3 attempts per window) and enforces cooldown timers (default: 300 seconds) to eliminate restart flapping.

### 2.5 Safe Recovery Controller (`app.monitoring.recovery_controller`)
- **Single-Use Approval Claim:** Transitions approval state from `approved` to `executing` atomically. Any concurrent or replayed execution request is rejected with `HTTP 409 Conflict`.
- **Database Container Locking:** Acquires a lease-expiring row in `container_recovery_locks` with a unique container index. Guarantees that two approvals cannot trigger simultaneous restarts on the same container. Stale locks (> 60s) from crashed workers are automatically reconciled.
- **Project Boundary Scoping:** Validates that the container belongs strictly to the authorized compose project (`autoheal`). Foreign containers (e.g. `ridenow-postgres`, `ridenow-redis`) are strictly rejected.
- **Docker Recovery Execution:** Issues controlled restart (`container.restart(timeout=10)`).
- **Application Health Verification:** Actively polls the container's published application health check endpoint on port 8001 (`/health`) up to 5 times.
- **Failure Persistence:** If restart or health verification fails, the outcome is recorded to `RecoveryResult` and `AuditEvent` without rolling back.
- **Terminal State:** Approval is marked `executed` or `failed`.

### 2.6 Append-Only Immutable Audit Trail (`app.database.models.AuditEvent`)
- Comprehensive chronological log of all control plane decisions (`incident_created`, `incident_resolved`, `recovery_approval_requested`, `recovery_approval_decided`, `recovery_started`, `recovery_succeeded`, `recovery_failed`, `demo_scenario_started`, `demo_scenario_reset`).
- No mutation or deletion API endpoints exist for audit records.

---

## 3. Technology Stack & Database Schema

- **Backend:** FastAPI, Python 3.12, Uvicorn, Docker SDK, SQLAlchemy 2.0.
- **Database:** SQLite with WAL mode, parameterized indexes on `(container_id, timestamp)`, `(status)`, and `(event_type)`.
- **Frontend:** React 18, Vite 6, TypeScript, Tailwind CSS, React Router v7, Recharts, Lucide React.
- **Target Test Environment:** Isolated Docker container (`autoheal-target`) listening on port 8001 with built-in bounded simulation capabilities.
