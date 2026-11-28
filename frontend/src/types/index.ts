export interface Container {
  id: string;
  name: string;
  image?: string;
  status: string;
  running: boolean;
  created_at?: string;
  discovered_at?: string;
  compose_project?: string;
  compose_service?: string;
  networks?: Record<string, { ip_address?: string; network_id?: string }>;
}

export interface InfrastructureSummary {
  total: number;
  running: number;
  not_running: number;
}

export interface TelemetryMetric {
  container_id: string;
  container_name: string;
  timestamp: string;
  cpu_percent: number;
  memory_usage_bytes: number;
  memory_limit_bytes: number;
  memory_percent: number;
  network_rx_bytes: number;
  network_tx_bytes: number;
  disk_read_bytes: number;
  disk_write_bytes: number;
  network_rx_bps: number;
  network_tx_bps: number;
  disk_read_bps: number;
  disk_write_bps: number;
  restart_count: number;
  uptime_seconds: number;
  container_state: string;
  error?: string;
}

export interface TelemetrySnapshotResponse {
  total: number;
  successful: number;
  failed: number;
  telemetry: TelemetryMetric[];
}

export interface TelemetryHistoryResponse {
  count: number;
  filters: {
    container_name?: string;
    minutes: number;
    limit: number;
  };
  history: TelemetryMetric[];
}

export interface Incident {
  id: number;
  container_id: string;
  container_name: string;
  metric_name: string;
  severity: 'warning' | 'critical' | string;
  observed_value: number;
  threshold_value: number;
  consecutive_samples: number;
  description: string;
  status: 'open' | 'resolved' | string;
  first_seen: string;
  last_seen: string;
  resolved_at?: string | null;
  resolution_reason?: string | null;
}

export interface IncidentListResponse {
  count: number;
  incidents: Incident[];
}

export interface LogEvidence {
  available: boolean;
  lines_scanned: number;
  matching_lines: string[];
  error?: string;
}

export interface IncidentDiagnosis {
  incident_id: number;
  container_name: string;
  metric_name: string;
  severity: string;
  diagnosis: string;
  confidence: 'low' | 'medium' | 'high' | string;
  evidence: string[];
  possible_causes: string[];
  log_evidence: LogEvidence;
  limitations: string[];
}

export interface ApprovalRequest {
  id: number;
  incident_id: number;
  container_id?: string;
  container_name: string;
  action: string;
  policy_id?: number;
  status: 'pending' | 'approved' | 'rejected' | 'executing' | 'executed' | 'failed' | string;
  requested_at: string;
  decided_at?: string | null;
  decided_by?: string | null;
  decision_reason?: string | null;
}

export interface ApprovalListResponse {
  count: number;
  approvals: ApprovalRequest[];
}

export interface RecoveryResult {
  id: number;
  approval_request_id: number;
  incident_id: number;
  container_id: string;
  container_name: string;
  action: string;
  status: 'started' | 'succeeded' | 'failed' | string;
  started_at: string;
  completed_at?: string | null;
  duration_seconds?: number | null;
  health_before?: string | null;
  health_after?: string | null;
  error_message?: string | null;
}

export interface RecoveryResultsResponse {
  total: number;
  count: number;
  offset: number;
  limit: number;
  results: RecoveryResult[];
}

export interface AuditEvent {
  id: number;
  event_type: string;
  resource_type: string;
  resource_id: string;
  actor: string;
  timestamp: string;
  details: Record<string, any> | string;
}

export interface AuditEventsResponse {
  total: number;
  count: number;
  offset: number;
  limit: number;
  events: AuditEvent[];
}

export interface RecoveryPolicy {
  id: number;
  policy_name: string;
  action: string;
  target_label: string;
  enabled: boolean;
  requires_approval: boolean;
  max_attempts: number;
  cooldown_seconds: number;
}

export interface DemoScenario {
  id: string;
  name: string;
  type: string;
  metric: string;
  target: string;
  description: string;
  duration_seconds: number;
  expected_severity: string;
}

export interface DemoStatusResponse {
  target_container: string;
  container_id: string | null;
  container_state: string;
  container_online: boolean;
  application_health: string;
  application_details: Record<string, any>;
  active_scenario: string | null;
  scenario_status: 'IDLE' | 'RUNNING' | 'COMPLETED' | 'FAILED';
  scenario_started_at: string | null;
  scenario_duration_seconds: number;
  scenario_remaining_seconds: number;
  workload_running: boolean;
  last_completed_scenario: string | null;
  recovery_failure_simulated: boolean;
  latest_telemetry: {
    cpu_percent: number;
    memory_percent: number;
    uptime_seconds: number;
    timestamp: string | null;
  } | null;
  active_incident: {
    id: number;
    metric_name: string;
    severity: string;
    observed_value: number;
    threshold_value: number;
    consecutive_samples: number;
    status: string;
  } | null;
  active_approval: {
    id: number;
    incident_id: number;
    status: string;
    action: string;
  } | null;
  latest_recovery: {
    id: number;
    status: string;
    health_before?: string;
    health_after?: string;
  } | null;
}

export interface SafetyCheck {
  name: string;
  status: 'passed' | 'failed' | 'warning';
  details: string;
}

export interface BlastRadiusInfo {
  risk_level: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  direct_dependents: Array<{
    name: string;
    compose_service?: string;
    status?: string;
    impact: string;
  }>;
  project_peers: Array<{
    name: string;
    compose_service?: string;
    impact: string;
  }>;
  shared_network_peers: Array<{
    name: string;
    shared_networks: string[];
    dependency_status: string;
    impact: string;
  }>;
  critical_services_in_environment: Array<{
    name: string;
    service?: string;
    project?: string;
    status: string;
    reason?: string;
  }>;
}

export interface RecoveryPreviewResponse {
  incident_id: number | null;
  target_container: string;
  container_id: string | null;
  proposed_recovery_action: string;
  policy_authorization_result: 'PERMITTED' | 'REJECTED';
  policy_name: string | null;
  required_approval_status: 'REQUIRED' | 'NOT_REQUIRED';
  current_approval_status: string;
  cooldown_eligibility: {
    eligible: boolean;
    remaining_cooldown_seconds: number;
    attempts_used: number;
    max_attempts: number;
    window_seconds: number;
  };
  container_scope_validation: {
    authorized: boolean;
    project: string;
    service: string;
  };
  expected_service_impact: string;
  potential_downtime: string;
  safety_checks: SafetyCheck[];
  can_execute: boolean;
  rejection_reason: string | null;
  all_rejection_reasons: string[];
  explanation: string;
  blast_radius: BlastRadiusInfo;
  is_dry_run: boolean;
}

export interface TopologyNode {
  id: string;
  full_id: string;
  name: string;
  image: string | null;
  status: string;
  running: boolean;
  compose_project: string | null;
  compose_service: string | null;
  networks: string[];
  is_critical: boolean;
  critical_reason: string | null;
  is_authorized_target: boolean;
}

export interface TopologyRelationship {
  source: string;
  target: string;
  type: 'explicit_dependency' | 'compose_project' | 'docker_network';
  confidence: 'confirmed' | 'unknown_application_dependency';
  label: string;
  description: string;
}

export interface TopologyResponse {
  total_nodes: number;
  nodes: TopologyNode[];
  relationships: TopologyRelationship[];
  timestamp: string | null;
}

export interface BlastRadiusResponse {
  container_name: string;
  container_id?: string;
  compose_project?: string | null;
  compose_service?: string | null;
  is_authorized_target?: boolean;
  is_critical?: boolean;
  risk_level: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  direct_dependents: Array<{
    name: string;
    compose_service?: string;
    status?: string;
    impact: string;
  }>;
  project_peers: Array<{
    name: string;
    compose_service?: string;
    impact: string;
  }>;
  shared_network_peers: Array<{
    name: string;
    shared_networks: string[];
    dependency_status: string;
    impact: string;
  }>;
  critical_services_in_environment: Array<{
    name: string;
    service?: string;
    project?: string;
    status: string;
    reason?: string;
  }>;
  summary: string;
}

export interface AnalyticsSummary {
  total_incidents: number;
  resolved_incidents: number;
  open_incidents: number;
  incident_resolution_rate: number;
  total_recovery_attempts: number;
  successful_recoveries: number;
  failed_recoveries: number;
  recovery_success_rate: number;
  mean_time_to_recovery_seconds: number;
  mean_recovery_execution_seconds: number;
  mean_approval_latency_seconds: number;
}

export interface RecoveryAnalyticsResponse {
  summary: AnalyticsSummary;
  container_distribution: Array<{
    container_name: string;
    incidents: number;
    recoveries: number;
    resolved: number;
  }>;
  metric_distribution: Array<{
    metric: string;
    count: number;
  }>;
  trend: Array<{
    time: string;
    incidents: number;
    recoveries: number;
  }>;
  has_data: boolean;
}

export interface TimelineEvent {
  phase: string;
  event_type: string;
  timestamp: string;
  actor: string;
  title: string;
  description: string;
  severity?: string;
  approval_id?: number;
  recovery_id?: number;
  action?: string;
  status?: string;
}

export interface IncidentTimelineResponse {
  incident_id: number;
  container_name: string;
  status: string;
  event_count: number;
  timeline: TimelineEvent[];
}

export interface ExternalTarget {
  id: number;
  name: string;
  metrics_url: string;
  environment: string;
  memory_limit_mb: number;
  enabled: boolean;
  last_status: string;
  last_latency_ms: number | null;
  last_scraped_at: string | null;
  last_error: string | null;
  latest_metrics: {
    cpu_percent: number;
    memory_percent: number;
    memory_usage_bytes: number;
    timestamp: string;
  } | null;
}
