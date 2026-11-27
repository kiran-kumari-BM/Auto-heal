# AutoHeal Live Demonstration Guide & Hackathon Script

## 1. Quick Demonstration Workflow (Step-by-Step)

AutoHeal includes a built-in **Demo Lab** (`/demo-lab`) that allows safe, bounded fault injection against the dedicated `autoheal-target` container on port 8001.

### Step 1: Start Services & Open Dashboard
Ensure both backend and frontend are running:
```bash
./scripts/start.sh
```
Open the dashboard in your browser:
```
http://127.0.0.1:5173/demo-lab
```

### Step 2: Verify Target Container Identity
Observe the target card:
- **Container Name:** `autoheal-target`
- **Port:** `8001`
- **Application Health:** `Healthy` (HTTP 200 on `http://127.0.0.1:8001/health`)
- **Telemetry:** Real-time baseline CPU (<1%) and RAM (~7%).

### Step 3: Trigger a Bounded Fault Scenario
Click **"Inject Fault Scenario"** on **High CPU Utilization**:
1. Confirm the modal dialog (`Confirm Fault Injection`).
2. AutoHeal starts a bounded 35-second computation strictly inside `autoheal-target`.
3. Notice: Live telemetry in the card and header updates. CPU % spikes above 85%.

### Step 4: Watch Anomaly Escalation
1. The telemetry worker samples the container every 10 seconds.
2. After 3 consecutive abnormal samples (> 80%), the Anomaly Detector triggers.
3. The Lifecycle Tracker updates: **Incident #X detected** (Severity: `WARNING`).

### Step 5: Inspect Automated Root Cause Diagnosis
1. Click **"Inspect Diagnosis"** or navigate to **AI Diagnosis** (`/diagnosis`).
2. Notice:
   - **Root Cause Synthesis:** `"Sustained CPU pressure"`.
   - **Confidence:** `MEDIUM CONFIDENCE` (genuinely calculated from metric ratios).
   - **Telemetry Evidence:** Number of samples analyzed, average CPU, peak CPU.
   - **Docker Log Evidence:** 100 log lines scanned from the live container.
   - **Diagnostic Limitations:** Metric-based hypotheses boundaries.

### Step 6: Request & Authorize Human Recovery
1. Click **"Request Recovery Approval"** on the diagnosis page.
2. Navigate to **Recovery Center** (`/recovery-center`).
3. Under the **Pending Human Decision** tab, review the request:
   - Incident ID, Target Container (`autoheal-target`), Proposed Action (`restart_container`).
4. Click **"Approve"**, enter SRE authorization notes, and confirm.

### Step 7: Safely Execute Recovery
1. Switch to the **Ready to Execute** tab.
2. Click **"Execute Recovery"**.
3. Review the safety confirmation modal explaining atomic single-use execution, database lock acquisition, and post-restart health check.
4. Click **"Proceed with Recovery"**.
5. Watch live progress:
   - Atomic state transitions to `executing`.
   - Container lock is acquired.
   - Docker issues container restart.
   - Post-restart application health verification polls port 8001 (`/health`).
   - Outcome: `SUCCEEDED` (duration: ~3.1s, Health Before: `healthy`, Health After: `healthy`).
   - Incident auto-resolves with resolution reason!

### Step 8: Verify Complete Audit Trail
Navigate to **Audit Logs** (`/audit-logs`) to observe the append-only chronological history:
- `demo_scenario_started`
- `incident_created`
- `recovery_approval_requested`
- `recovery_approval_decided`
- `recovery_started`
- `recovery_succeeded`
- `incident_resolved`

---

## 2. 5-Minute Hackathon Presentation Script

**Speaker Setup:** Open `http://127.0.0.1:5173` on screen. Keep a terminal open on the side.

---

### [0:00 - 0:45] Minute 1: The Problem & Traditional Monitoring Gaps
> *"Good morning judges. Every engineering team here has suffered from 3 AM on-call fatigue. Traditional observability tools like Datadog, Prometheus, or New Relic do a great job alerting us when a CPU threshold spikes or a service degrades. But that is where they stop.*
>
> *They wake up a human engineer to do what is often a routine, mechanical mitigation: check the logs, verify the pod, restart the container, and wait around to make sure it recovered.*
>
> *On the flip side, naive auto-restart scripts are dangerous. They trigger cascading restart loops, lack concurrency control, fail to verify application health, and restart the wrong production databases. Today, we are presenting **AutoHeal**: an autonomous SRE control plane that brings human-in-the-loop governance to closed-loop container self-healing."*

---

### [0:45 - 1:45] Minute 2: Architecture & Live Fleet Overview
*(Navigate to Fleet Overview `/`)*
> *"Here is the AutoHeal Control Plane running against our containerized microservice fleet. Notice the top header indicates our FastAPI backend is live with under 10ms latency.
>
> AutoHeal has six core architectural engines:
> 1. A continuous telemetry collector reading Docker cgroup metrics and calculating network and disk throughput.
> 2. A sliding-window anomaly detector that requires N consecutive violations before creating an incident—filtering out transient noise.
> 3. An automated multimodal diagnostic engine correlating telemetry and Docker logs.
> 4. A policy engine governing allowed recovery actions, attempt budgets, and cooldown timers.
> 5. A safe recovery controller enforcing atomic single-use approvals and database-level container locking.
> 6. An append-only immutable audit trail."*

---

### [1:45 - 2:45] Minute 3: Bounded Fault Injection & Anomaly Detection
*(Navigate to Demo Lab `/demo-lab`)*
> *"Let's see it in action. In our Demo Lab, we have our target service `autoheal-target` running on port 8001. We never fabricate metrics or invent database rows—every test is real.
>
> I am going to trigger a bounded High CPU workload. Notice every action requires explicit operator confirmation. When confirmed, a bounded workload runs inside `autoheal-target`.
>
> Looking at our live vitals, CPU immediately spikes above 85%. Our background telemetry worker picks up the real cgroup metrics. Because our policy mandates 3 consecutive samples to eliminate false positives, AutoHeal waits 30 seconds before escalating.
>
> And right there: Incident #1 has been created automatically."*

---

### [2:45 - 3:45] Minute 4: Root Cause Diagnosis & Human Approval Gate
*(Navigate to AI Diagnosis `/diagnosis?incident_id=1`)*
> *"Instead of leaving the on-call engineer guessing, AutoHeal immediately generates an automated Root Cause Analysis.
>
> Notice what is on screen:
> - The diagnosis identifies: 'Sustained CPU pressure'.
> - It reports a calculated confidence tier based on historical telemetry ratios.
> - It displays the exact metrics analyzed, and scans the container's recent Docker logs for matching exceptions.
> - It highlights diagnostic limitations—truthfully acknowledging what can and cannot be proven from metrics alone.
>
> Now, we click 'Request Recovery Approval'. AutoHeal does NOT blindly restart containers. It creates a formal approval request."*

---

### [3:45 - 4:45] Minute 5: Safe Execution, Verified Recovery & Auditability
*(Navigate to Recovery Center `/recovery-center`)*
> *"Here in the Recovery Center is where human oversight meets autonomous execution.
>
> As the SRE Operator, I review the pending request. I click 'Approve'.
> Now the request is ready for execution. When I click 'Execute Recovery':
> 1. AutoHeal claims the approval atomically. If another worker tries to execute it, it gets an immediate HTTP 409 Conflict.
> 2. It acquires a container lock in SQLite with a 60-second lease expiry.
> 3. It validates that the container belongs to our authorized compose project—protecting our RideNow PostgreSQL and Redis databases from accidental interference.
> 4. It executes the Docker restart.
> 5. Crucially: it verifies post-restart application health on port 8001 `/health`.
>
> Look at the result: Status Succeeded in 3.1 seconds. Health before: healthy, Health after: healthy.
> And looking at our incidents list: the incident has been automatically resolved with a full resolution reason and timestamp."*

---

### [4:45 - 5:00] Conclusion & Takeaway
*(Navigate to Audit Logs `/audit-logs`)*
> *"Finally, every action is persisted in an append-only, tamper-evident audit trail for SOC2 and regulatory compliance.
>
> AutoHeal automates the toil of detection, diagnosis, and post-health verification, while keeping human engineers firmly in control of remediation authority.
>
> Thank you, and we welcome your questions!"*

---

## 3. Automated vs. Human-Approved Matrix

| Platform Responsibility | Automated by Engine | Requires Human Approval |
| :--- | :---: | :---: |
| Docker Container Discovery | Yes | - |
| Telemetry Sampling & Throughput Rate Computation | Yes | - |
| Sliding-Window Anomaly Detection (Consecutive Samples) | Yes | - |
| Incident Creation & Deduplication | Yes | - |
| Historical Metric & Log Diagnostic Synthesis | Yes | - |
| Recovery Action Authorization | - | **Yes (SRE Operator Gate)** |
| Recovery Execution Trigger | - | **Yes (Single-Use Action)** |
| Container Lock Claim & Cooldown Enforcement | Yes | - |
| Docker Container Restart | Yes | - |
| Post-Restart Application Health Verification | Yes | - |
| Audit Trail Logging & Compliance Records | Yes | - |
| Incident Auto-Resolution (Post Verification) | Yes | - |
