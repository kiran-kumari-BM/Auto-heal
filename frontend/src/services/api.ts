import axios from 'axios';
import {
  ApprovalListResponse,
  AuditEvent,
  AuditEventsResponse,
  BlastRadiusResponse,
  Container,
  ExternalTarget,
  IncidentDiagnosis,
  IncidentListResponse,
  IncidentTimelineResponse,
  InfrastructureSummary,
  RecoveryAnalyticsResponse,
  RecoveryPolicy,
  RecoveryPreviewResponse,
  RecoveryResult,
  RecoveryResultsResponse,
  TelemetryHistoryResponse,
  TelemetrySnapshotResponse,
  TopologyResponse,
} from '../types';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const checkHealth = async () => {
  const res = await api.get('/health');
  return res.data;
};

export const getInfrastructureSummary = async (): Promise<InfrastructureSummary> => {
  const res = await api.get('/api/v1/infrastructure/summary');
  return res.data;
};

export const getContainers = async (): Promise<{ total: number; containers: Container[] }> => {
  const res = await api.get('/api/v1/infrastructure/containers');
  return res.data;
};

export const getTelemetrySnapshot = async (): Promise<TelemetrySnapshotResponse> => {
  const res = await api.get('/api/v1/telemetry/snapshot');
  return res.data;
};

export const getTelemetryHistory = async (params?: {
  container_name?: string;
  minutes?: number;
  limit?: number;
}): Promise<TelemetryHistoryResponse> => {
  const res = await api.get('/api/v1/telemetry/history', { params });
  return res.data;
};

export const getIncidents = async (params?: {
  status?: string;
  limit?: number;
}): Promise<IncidentListResponse> => {
  const queryParams = { ...params };
  if (!queryParams.status) {
    queryParams.status = 'all';
  }
  const res = await api.get('/api/v1/incidents/', { params: queryParams });
  return res.data;
};

export const getIncidentDiagnosis = async (incidentId: number): Promise<IncidentDiagnosis> => {
  const res = await api.get(`/api/v1/incidents/${incidentId}/diagnosis`);
  return res.data;
};

export const getApprovals = async (
  status: string = 'all',
  limit: number = 100
): Promise<ApprovalListResponse> => {
  const res = await api.get('/api/v1/approvals/', { params: { status, limit } });
  return res.data;
};

export const requestApproval = async (
  incidentId: number,
  action: string = 'restart_container'
): Promise<any> => {
  const res = await api.post(`/api/v1/approvals/request/${incidentId}`, { action });
  return res.data;
};

export const decideApproval = async (
  requestId: number,
  decision: 'approved' | 'rejected',
  reason: string
): Promise<any> => {
  const res = await api.post(`/api/v1/approvals/${requestId}/decision`, { decision, reason });
  return res.data;
};

export const executeApproval = async (requestId: number): Promise<any> => {
  const res = await api.post(`/api/v1/approvals/${requestId}/execute`);
  return res.data;
};

export const getRecoveryResults = async (params?: {
  container_name?: string;
  incident_id?: number;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<RecoveryResultsResponse> => {
  const res = await api.get('/api/v1/recovery/results', { params });
  return res.data;
};

export const getRecoveryResult = async (resultId: number): Promise<RecoveryResult> => {
  const res = await api.get(`/api/v1/recovery/results/${resultId}`);
  return res.data;
};

export const getAuditEvents = async (params?: {
  event_type?: string;
  resource_type?: string;
  resource_id?: string;
  container_reference?: string;
  incident_id?: number;
  from_date?: string;
  to_date?: string;
  limit?: number;
  offset?: number;
}): Promise<AuditEventsResponse> => {
  const res = await api.get('/api/v1/audit/events', { params });
  return res.data;
};

export const getAuditEvent = async (eventId: number): Promise<AuditEvent> => {
  const res = await api.get(`/api/v1/audit/events/${eventId}`);
  return res.data;
};

export const getPolicies = async (): Promise<{ count: number; policies: RecoveryPolicy[] }> => {
  const res = await api.get('/api/v1/policies/');
  return res.data;
};

export const getDemoScenarios = async (): Promise<{ target: string; scenarios: import('../types').DemoScenario[] }> => {
  const res = await api.get('/api/v1/demo/scenarios');
  return res.data;
};

export const getDemoStatus = async (): Promise<import('../types').DemoStatusResponse> => {
  const res = await api.get('/api/v1/demo/status');
  return res.data;
};

export const startDemoScenario = async (scenarioId: string): Promise<any> => {
  const res = await api.post(`/api/v1/demo/scenarios/${scenarioId}/start`);
  return res.data;
};

export const resetDemoState = async (): Promise<any> => {
  const res = await api.post('/api/v1/demo/reset');
  return res.data;
};

export const getRecoveryPreview = async (
  target: number | { approval_request_id?: number; incident_id?: number; action?: string }
): Promise<RecoveryPreviewResponse> => {
  if (typeof target === 'number') {
    const res = await api.get(`/api/v1/recovery/preview/${target}`);
    return res.data;
  }
  const res = await api.post('/api/v1/recovery/preview', target);
  return res.data;
};

export const getTopology = async (): Promise<TopologyResponse> => {
  const res = await api.get('/api/v1/infrastructure/topology');
  return res.data;
};

export const getBlastRadius = async (containerName: string): Promise<BlastRadiusResponse> => {
  const res = await api.get(`/api/v1/infrastructure/blast-radius/${encodeURIComponent(containerName)}`);
  return res.data;
};

export const getRecoveryAnalytics = async (): Promise<RecoveryAnalyticsResponse> => {
  const res = await api.get('/api/v1/analytics/recovery');
  return res.data;
};

export const getIncidentTimeline = async (incidentId: number): Promise<IncidentTimelineResponse> => {
  const res = await api.get(`/api/v1/incidents/${incidentId}/timeline`);
  return res.data;
};

export const getExternalTargets = async (): Promise<{ total: number; targets: ExternalTarget[] }> => {
  const res = await api.get('/api/v1/external-targets');
  return res.data;
};

export const createExternalTarget = async (payload: {
  name: string;
  metrics_url: string;
  environment: string;
  memory_limit_mb: number;
}): Promise<ExternalTarget> => {
  const res = await api.post('/api/v1/external-targets', payload);
  return res.data;
};

export const testExternalTarget = async (id: number): Promise<any> => {
  const res = await api.post(`/api/v1/external-targets/${id}/test`);
  return res.data;
};

export const deleteExternalTarget = async (id: number): Promise<void> => {
  await api.delete(`/api/v1/external-targets/${id}`);
};

export interface CompanyUser {
  id: number;
  company_name: string;
  email: string;
  role: string;
}

export const signupCompany = async (payload: {
  company_name: string;
  email: string;
  password: string;
  websites: Array<{
    name: string;
    metrics_url: string;
    environment: string;
    memory_limit_mb: number;
  }>;
}): Promise<{ token: string; user: CompanyUser; registered_websites: any[] }> => {
  const res = await api.post('/api/v1/auth/signup', payload);
  return res.data;
};

export const loginCompany = async (payload: {
  email: string;
  password: string;
}): Promise<{ token: string; user: CompanyUser }> => {
  const res = await api.post('/api/v1/auth/login', payload);
  return res.data;
};

export const getCurrentUser = async (token: string): Promise<CompanyUser> => {
  const res = await api.get('/api/v1/auth/me', {
    headers: { Authorization: `Bearer ${token}` },
  });
  return res.data;
};

const authHeader = () => {
  const token = localStorage.getItem('autoheal_auth_token');
  return token ? { Authorization: `Bearer ${token}` } : {};
};

export const listApplications = async () => {
  const res = await api.get('/api/v1/applications', { headers: authHeader() });
  return res.data;
};

export const enrollApplication = async (payload: {
  name: string;
  description: string;
  technology: string;
  environment: string;
  metrics_enabled: boolean;
  logs_enabled: boolean;
  traces_enabled: boolean;
}) => {
  const res = await api.post('/api/v1/applications', payload, { headers: authHeader() });
  return res.data;
};

export const rotateApplicationToken = async (appUid: string) => {
  const res = await api.post(`/api/v1/applications/${appUid}/rotate-token`, {}, { headers: authHeader() });
  return res.data;
};

export const revokeApplicationTokens = async (appUid: string) => {
  const res = await api.post(`/api/v1/applications/${appUid}/revoke`, {}, { headers: authHeader() });
  return res.data;
};

export const getApplicationTelemetry = async (appUid: string) => {
  const res = await api.get(`/api/v1/applications/${appUid}/telemetry`, { headers: authHeader() });
  return res.data;
};

export const testOtlpConnection = async (ingestionToken: string) => {
  const res = await api.post(
    '/api/v1/otlp/v1/metrics',
    { cpu_percent: 18.5, memory_percent: 34.2, memory_usage_bytes: 179306496 },
    { headers: { Authorization: `Bearer ${ingestionToken}` } }
  );
  return res.data;
};

export default api;
