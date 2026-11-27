from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter
from sqlalchemy import desc

from app.database.database import SessionLocal
from app.database.models import ApprovalRequest, Incident, RecoveryResult

router = APIRouter(
    prefix="/analytics",
    tags=["Recovery Analytics"],
)


@router.get("/recovery")
def get_recovery_analytics() -> Dict[str, Any]:
    """
    Computes rigorous recovery analytics exclusively from persisted database records:
    - Mean Time to Recovery (MTTR)
    - Recovery Success Rate
    - Total, Resolved, and Failed Incidents
    - Human Approval Decision Latency
    - Container & Metric Incident Distributions
    Handles empty datasets gracefully without fabricating values.
    """
    session = SessionLocal()
    try:
        incidents = session.query(Incident).all()
        recoveries = session.query(RecoveryResult).all()
        approvals = session.query(ApprovalRequest).all()

        total_incidents = len(incidents)
        resolved_incidents = sum(1 for inc in incidents if inc.status == "resolved")
        open_incidents = sum(1 for inc in incidents if inc.status == "open")

        resolution_rate = round((resolved_incidents / total_incidents * 100), 2) if total_incidents > 0 else 0.0

        # Mean Time to Resolution (Incident MTTR in seconds)
        mttr_incident_deltas = []
        for inc in incidents:
            if inc.status == "resolved" and inc.resolved_at and inc.first_seen:
                t_res = inc.resolved_at
                t_seen = inc.first_seen
                if t_res.tzinfo is None:
                    t_res = t_res.replace(tzinfo=timezone.utc)
                if t_seen.tzinfo is None:
                    t_seen = t_seen.replace(tzinfo=timezone.utc)
                delta_sec = (t_res - t_seen).total_seconds()
                if delta_sec >= 0:
                    mttr_incident_deltas.append(delta_sec)

        mean_mttr_incident_seconds = (
            round(sum(mttr_incident_deltas) / len(mttr_incident_deltas), 2)
            if mttr_incident_deltas
            else 0.0
        )

        # Recovery Execution Stats
        total_recoveries = len(recoveries)
        successful_recoveries = sum(1 for r in recoveries if r.status == "succeeded")
        failed_recoveries = sum(1 for r in recoveries if r.status == "failed")
        recovery_success_rate = (
            round((successful_recoveries / total_recoveries * 100), 2)
            if total_recoveries > 0
            else 0.0
        )

        # Recovery Execution Duration (Execution MTTR)
        exec_durations = []
        for r in recoveries:
            if r.started_at and r.completed_at:
                t_start = r.started_at
                t_end = r.completed_at
                if t_start.tzinfo is None:
                    t_start = t_start.replace(tzinfo=timezone.utc)
                if t_end.tzinfo is None:
                    t_end = t_end.replace(tzinfo=timezone.utc)
                dur = (t_end - t_start).total_seconds()
                if dur >= 0:
                    exec_durations.append(dur)

        mean_recovery_execution_seconds = (
            round(sum(exec_durations) / len(exec_durations), 2)
            if exec_durations
            else 0.0
        )

        # Human Approval Decision Latency
        approval_latencies = []
        for app in approvals:
            if app.decided_at and app.requested_at:
                t_dec = app.decided_at
                t_req = app.requested_at
                if t_dec.tzinfo is None:
                    t_dec = t_dec.replace(tzinfo=timezone.utc)
                if t_req.tzinfo is None:
                    t_req = t_req.replace(tzinfo=timezone.utc)
                lat = (t_dec - t_req).total_seconds()
                if lat >= 0:
                    approval_latencies.append(lat)

        mean_approval_latency_seconds = (
            round(sum(approval_latencies) / len(approval_latencies), 2)
            if approval_latencies
            else 0.0
        )

        # Container Distribution
        container_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"incidents": 0, "recoveries": 0, "resolved": 0})
        for inc in incidents:
            container_stats[inc.container_name]["incidents"] += 1
            if inc.status == "resolved":
                container_stats[inc.container_name]["resolved"] += 1

        for r in recoveries:
            container_stats[r.container_name]["recoveries"] += 1

        container_distribution = [
            {
                "container_name": cname,
                "incidents": data["incidents"],
                "recoveries": data["recoveries"],
                "resolved": data["resolved"],
            }
            for cname, data in sorted(container_stats.items(), key=lambda x: x[1]["incidents"], reverse=True)
        ]

        # Metric Distribution
        metric_counts: Dict[str, int] = defaultdict(int)
        for inc in incidents:
            metric_counts[inc.metric_name] += 1

        metric_distribution = [
            {"metric": metric, "count": count}
            for metric, count in sorted(metric_counts.items(), key=lambda x: x[1], reverse=True)
        ]

        # Historical Trend Points (From database incidents and recoveries)
        trend_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"incidents": 0, "recoveries": 0})
        for inc in incidents:
            t = inc.first_seen
            if t:
                date_key = t.strftime("%Y-%m-%d %H:00")
                trend_map[date_key]["incidents"] += 1

        for r in recoveries:
            t = r.started_at
            if t:
                date_key = t.strftime("%Y-%m-%d %H:00")
                trend_map[date_key]["recoveries"] += 1

        trend_points = [
            {
                "time": k,
                "incidents": v["incidents"],
                "recoveries": v["recoveries"],
            }
            for k, v in sorted(trend_map.items())
        ]

        return {
            "summary": {
                "total_incidents": total_incidents,
                "resolved_incidents": resolved_incidents,
                "open_incidents": open_incidents,
                "incident_resolution_rate": resolution_rate,
                "total_recovery_attempts": total_recoveries,
                "successful_recoveries": successful_recoveries,
                "failed_recoveries": failed_recoveries,
                "recovery_success_rate": recovery_success_rate,
                "mean_time_to_recovery_seconds": mean_mttr_incident_seconds,
                "mean_recovery_execution_seconds": mean_recovery_execution_seconds,
                "mean_approval_latency_seconds": mean_approval_latency_seconds,
            },
            "container_distribution": container_distribution,
            "metric_distribution": metric_distribution,
            "trend": trend_points,
            "has_data": (total_incidents > 0 or total_recoveries > 0),
        }
    finally:
        session.close()
