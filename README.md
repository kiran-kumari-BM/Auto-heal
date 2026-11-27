# AutoHeal: Autonomous SRE Control Plane & Self-Healing Platform

AutoHeal is an autonomous SRE control plane and closed-loop self-healing system designed for containerized microservice architectures. It pairs real-time Docker cgroup telemetry with automated root cause diagnosis, policy-based human approval workflows, atomic single-use recovery execution, and post-restart application health verification.

---

## Key Highlights

- **Real-Time Observability:** Continuous cgroup sampling with dynamic calculation of network (RX/TX) and disk (R/W) throughput rates in bytes per second.
- **Sliding-Window Anomaly Detection:** Requires $N$ consecutive abnormal samples (default: 3) to eliminate transient noise and false positives.
- **Automated Root Cause Diagnosis:** Multimodal analysis synthesizing timeseries metric ratios with live container logs to produce confidence-tiered hypotheses.
- **Human-in-the-Loop Governance:** Formal approval requests gating all remediation actions—preventing rogue automation.
- **Enterprise Concurrency Safeguards:** Atomic conditional execution claims (`approved` $\to$ `executing`, HTTP 409 on re-execution), lease-backed container locking (`container_recovery_locks`), and cooldown rate limiting.
- **Verified Self-Healing:** Actively validates application health endpoints (`/health` on port 8001) post-restart before resolving incidents.
- **Append-Only Immutable Audit Trail:** Complete tamper-evident record of all operational actions and state transitions.
- **Interactive Demo Lab:** Built-in controlled simulation environment with bounded fault injection exclusively targeting `autoheal-target`.

---

## Architecture Overview

```
+-----------------------------------------------------------------------------------+
|                              AutoHeal Control Plane                                |
|                                                                                   |
|  +-------------------+      +-------------------+      +-----------------------+  |
|  | Telemetry Worker  | ---> | Anomaly Detector  | ---> | Automated Root Cause  |  |
|  | (Docker cgroups)  |      | (Sliding window)  |      | Diagnostic Engine     |  |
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

## Quickstart (One-Command Startup)

### Prerequisites
- macOS or Linux
- Docker Engine / Docker Desktop running
- Python 3.12+
- Node.js 18+ and npm

### 1. Launch Platform
```bash
./scripts/start.sh
```
This script will:
1. Initialize the SQLite database and run schema migrations.
2. Launch the FastAPI backend on `http://127.0.0.1:8000`.
3. Launch the React + Vite frontend on `http://127.0.0.1:5173`.
4. Verify backend health check automatically.

### 2. Access Dashboards
- **Frontend Dashboard:** [http://127.0.0.1:5173](http://127.0.0.1:5173)
- **Demo Lab:** [http://127.0.0.1:5173/demo-lab](http://127.0.0.1:5173/demo-lab)
- **Interactive API Documentation:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Target Microservice:** [http://127.0.0.1:8001](http://127.0.0.1:8001)

### 3. Graceful Shutdown
```bash
./scripts/stop.sh
```

---

## Project Structure

```text
AutoHeal/
├── backend/
│   ├── app/
│   │   ├── adapters/docker/        # Docker SDK discovery, cgroup telemetry, logs
│   │   ├── api/v1/endpoints/       # FastAPI REST routers (telemetry, incidents, approvals, etc.)
│   │   ├── database/               # SQLAlchemy models and schema migrations
│   │   ├── monitoring/             # Telemetry worker, detector, diagnosis, recovery controller
│   │   └── main.py                 # FastAPI application factory and lifecycle
│   ├── tests/                      # Pytest automated test suite (24 tests)
│   └── autoheal.db                 # SQLite local database
├── frontend/
│   ├── src/
│   │   ├── components/             # Layout (Sidebar, Header), Modals, Badges
│   │   ├── context/                # Toast notifications & Backend Connection polling
│   │   ├── pages/                  # 10 Dashboard pages (Overview, Monitoring, Demo Lab, etc.)
│   │   ├── services/api.ts         # Axios REST client with typed contracts
│   │   └── types/index.ts          # TypeScript domain models
│   ├── package.json
│   └── vite.config.ts              # Vite proxy configuration to backend
├── documentation/
│   ├── ARCHITECTURE.md             # In-depth architectural specification
│   ├── DEMO_GUIDE.md               # Live demonstration guide & 5-minute hackathon script
│   ├── API_REFERENCE.md            # Complete REST API documentation
│   ├── SECURITY.md                 # Concurrency control & safeguard guarantees
│   └── KNOWN_LIMITATIONS.md        # Technical boundaries and roadmap
├── scripts/
│   ├── start.sh                    # Automated startup script
│   └── stop.sh                     # Graceful shutdown script
├── docker-compose.demo.yml         # Isolated target service container specification
└── .env.example                    # Environment variable template
```

---

## Live Demonstration Guide

To run a live demonstration of autonomous incident detection, root cause analysis, and verified remediation:
1. Navigate to the **Demo Lab** at `http://127.0.0.1:5173/demo-lab`.
2. Select **High CPU Utilization** and click **Inject Fault Scenario**.
3. Confirm the modal. The CPU load will immediately spike inside `autoheal-target`.
4. Observe the **Incident Management** page: after 3 consecutive samples (30s), a real incident is created.
5. Open **AI Diagnosis**: review the synthesized root cause hypotheses, telemetry evidence, and Docker log lines.
6. Click **Request Recovery Approval**, navigate to the **Recovery Center**, and approve the request.
7. Click **Execute Recovery**: observe the atomic claim, container lock acquisition, container restart, and post-restart application health verification.
8. Verify that the incident automatically transitions to `resolved` and inspect the complete audit trail in **Audit Logs**.

For the full 5-minute hackathon presentation script, see [DEMO_GUIDE.md](documentation/DEMO_GUIDE.md).

---

## Test Verification

Run the complete backend test suite:
```bash
cd backend
PYTHONPATH=. .venv/bin/pytest -v tests/
```
*Result: 24 passed (100% pass rate).*

Verify the frontend production build:
```bash
cd frontend
npm run build
```
*Result: TypeScript compilation and Vite bundling successful.*
