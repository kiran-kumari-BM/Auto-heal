# AutoHeal Known Limitations & Production Roadmap

This document outlines architectural boundaries and planned enterprise enhancements for AutoHeal.

---

## 1. Single-Node Docker Engine Boundary
- **Current State:** AutoHeal interfaces with the local Docker daemon via `/var/run/docker.sock`.
- **Limitation:** In multi-node Kubernetes or distributed cloud clusters, container cgroups are distributed across multiple host nodes.
- **Production Roadmap:** Implement a lightweight DaemonSet or node-agent pattern where a centralized AutoHeal controller communicates with local node agents via gRPC/mTLS.

## 2. Recovery Action Breadth
- **Current State:** The supported recovery action is `restart_container` with post-restart HTTP health check.
- **Limitation:** Complex microservice degradations may require actions such as scaling replica counts, clearing ephemeral caches, rolling back canary deployments, or cordoning unhealthy nodes.
- **Production Roadmap:** Introduce pluggable remediation providers (e.g. Kubernetes Deployment patch, Helm rollback, AWS AutoScaling group scaling).

## 3. Database Concurrency & Storage
- **Current State:** The platform utilizes SQLite with WAL mode, custom busy timeouts, and indexed queries.
- **Limitation:** While highly performant and zero-dependency for single-node deployments and hackathon demonstrations (tested up to 50 concurrent worker threads), multi-region active-active deployments require horizontally scalable relational storage.
- **Production Roadmap:** Switch to managed PostgreSQL or CockroachDB for multi-region active-active clustering.

## 4. Multi-Tenant Role-Based Access Control (RBAC)
- **Current State:** The control plane is designed for internal SRE operator access on protected networks or local host. Authentication is currently perimeter-based.
- **Limitation:** There is no granular RBAC distinguishing between Junior Developers (view only), SREs (approve/execute), and Compliance Auditors (read-only audit logs).
- **Production Roadmap:** Implement OIDC/OAuth2 authentication (e.g. Okta, Keycloak, Google Workspace) with JWT role-claim validation on approval and execution endpoints.

## 5. Diagnostic Depth Beyond Logs & Metrics
- **Current State:** The Root Cause Diagnostic engine correlates 10-minute historical telemetry with 100 recent Docker container stderr/stdout log lines.
- **Limitation:** Distributed tracing (e.g. OpenTelemetry spans, eBPF network latency, database slow query logs) is not yet ingested.
- **Production Roadmap:** Ingest OpenTelemetry traces and Jaeger spans to attribute upstream service bottlenecks.
