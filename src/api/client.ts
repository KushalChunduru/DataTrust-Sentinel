import type {
  ApiRole,
  AuditEvent,
  Classification,
  ClassificationScan,
  ComplianceMapping,
  Domain,
  DomainDetail,
  DomainHealth,
  DomainInput,
  DriftReport,
  ImpactNode,
  LineageGraph,
  LineageIngestResult,
  OpenLineageEvent,
  Contract,
  ContractCompliance,
  ProfileSnapshot,
  ProfilingRun,
  SchemaChangeSummary,
  RuleExecution,
  SchemaChange,
  SensitivityLabel,
  TokenPair,
  UserProfile,
} from './types'

const BASE = '/api/v1'

export interface CursorPage<T> {
  items: T[]
  next_cursor: string | null
  has_more: boolean
}

/** Supplied by the auth store, so this module does not depend on it. */
export interface SessionHandlers {
  accessToken: () => string | null
  /** Resolves true when a new access token is available. */
  refresh: () => Promise<boolean>
  unauthorized: () => void
}

let session: SessionHandlers | null = null

export function setSessionHandlers(handlers: SessionHandlers): void {
  session = handlers
}

export class ApiError extends Error {
  constructor(readonly status: number, detail: string) {
    super(`API ${status}: ${detail}`)
  }
}

async function send<T>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(init.headers)
  // The browser sets the multipart boundary itself for form data.
  if (!(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const res = await fetch(`${BASE}${path}`, { ...init, headers })
  if (!res.ok) throw new ApiError(res.status, await res.text().catch(() => ''))
  if (res.status === 204) return undefined as T
  return res.json()
}

/** An authenticated request, retried once after refreshing an expired token. */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  try {
    return await send<T>(path, init, session?.accessToken())
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || !session) throw error
    if (await session.refresh()) return send<T>(path, init, session.accessToken())
    session.unauthorized()
    throw error
  }
}

/** Token endpoints bypass the retry logic: a 401 from them is final. */
export const authApi = {
  login: (email: string, password: string) =>
    send<TokenPair>('/users/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  refreshToken: (refreshToken: string) =>
    send<TokenPair>('/users/refresh', { method: 'POST', body: JSON.stringify({ refresh_token: refreshToken }) }),
  logout: (accessToken: string, refreshToken: string) =>
    send<{ message: string }>(
      '/users/logout',
      { method: 'POST', body: JSON.stringify({ refresh_token: refreshToken }) },
      accessToken,
    ),
}

function query(params: object = {}): string {
  const q = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') q.set(key, String(value))
  }
  const text = q.toString()
  return text ? `?${text}` : ''
}

const post = (body?: unknown): RequestInit => ({ method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })
const put = (body: unknown): RequestInit => ({ method: 'PUT', body: JSON.stringify(body) })

export const api = {
  health: () => request<{ status: string; timestamp: string }>('/health'),
  healthReady: () => request<{ status: string; checks: Record<string, string> }>('/health/ready'),

  listSources: (limit = 50) => request<CursorPage<any>>(`/sources?limit=${limit}`),
  createSource: (body: any) => request<any>('/sources', { method: 'POST', body: JSON.stringify(body) }),
  getSource: (id: string) => request<any>(`/sources/${id}`),

  listAssets: (params?: { source_id?: string; domain?: string; limit?: number }) => {
    const q = new URLSearchParams()
    if (params?.source_id) q.set('source_id', params.source_id)
    if (params?.domain) q.set('domain', params.domain)
    q.set('limit', String(params?.limit ?? 50))
    return request<CursorPage<any>>(`/assets?${q}`)
  },
  getAsset: (id: string) => request<any>(`/assets/${id}`),
  getAssetColumns: (id: string) => request<any[]>(`/assets/${id}/columns`),

  listAnomalies: (params?: { asset_id?: string; severity?: string; status?: string; limit?: number }) => {
    const q = new URLSearchParams()
    if (params?.asset_id) q.set('asset_id', params.asset_id)
    if (params?.severity) q.set('severity', params.severity)
    if (params?.status) q.set('status', params.status)
    q.set('limit', String(params?.limit ?? 50))
    return request<CursorPage<any>>(`/anomalies?${q}`)
  },
  getAnomaly: (id: string) => request<any>(`/anomalies/${id}`),

  listIncidents: (params?: { status?: string; severity?: string; limit?: number }) => {
    const q = new URLSearchParams()
    if (params?.status) q.set('status', params.status)
    if (params?.severity) q.set('severity', params.severity)
    q.set('limit', String(params?.limit ?? 50))
    return request<CursorPage<any>>(`/incidents?${q}`)
  },
  createIncident: (body: any) => request<any>('/incidents', { method: 'POST', body: JSON.stringify(body) }),
  getIncident: (id: string) => request<any>(`/incidents/${id}`),
  sloDashboard: () => request<{ slo_summary: Record<string, Record<string, number>> }>('/incidents/dashboard/slo'),

  listRules: (params?: { asset_id?: string; limit?: number }) => {
    const q = new URLSearchParams()
    if (params?.asset_id) q.set('asset_id', params.asset_id)
    q.set('limit', String(params?.limit ?? 50))
    return request<CursorPage<any>>(`/rules?${q}`)
  },

  updateIncident: (id: string, body: any) => request<any>(`/incidents/${id}`, { method: 'PUT', body: JSON.stringify(body) }),

  createRule: (body: any) => request<any>('/rules', { method: 'POST', body: JSON.stringify(body) }),
  deleteRule: (id: string) => request<void>(`/rules/${id}`, { method: 'DELETE' }),

  acknowledgeAnomaly: (id: string, data: { label: 'TP' | 'FP'; comment?: string }) =>
    request<any>(`/anomalies/${id}/acknowledge`, { method: 'PATCH', body: JSON.stringify(data) }),

  updateSource: (id: string, body: any) => request<any>(`/sources/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  deleteSource: (id: string) => request<void>(`/sources/${id}`, { method: 'DELETE' }),

  listAlertChannels: (limit = 50) => request<CursorPage<any>>(`/alerts/channels?limit=${limit}`),
  createAlertChannel: (body: any) => request<any>('/alerts/channels', { method: 'POST', body: JSON.stringify(body) }),
  deleteAlertChannel: (id: string) => request<void>(`/alerts/channels/${id}`, { method: 'DELETE' }),

  listProfilingRuns: () => request<ProfilingRun[]>('/profiling/runs'),
  listSchemaChanges: (limit = 100) => request<CursorPage<SchemaChangeSummary>>(`/assets/schema-changes?limit=${limit}`),
  getContracts: () => request<CursorPage<Contract>>('/contracts?limit=50'),
  getContractCompliance: (id: string) => request<ContractCompliance>(`/contracts/${id}/compliance`),
  updateRule: (id: string, data: { enabled: boolean }) => request<{ id: string }>(`/rules/${id}`, put(data)),

  listSchedulerJobs: () => request<any>('/scheduler/jobs'),

  triggerProfiling: (assetId: string) => request<ProfilingRun>(`/profiling/runs${query({ asset_id: assetId })}`, post()),

  uploadCsv: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return request<any>('/upload/csv', { method: 'POST', body: formData })
  },

  getTrustScore: (assetId: string) => request<any>(`/trust-scores/${assetId}`),
  getTrustScoreHistory: (assetId: string, days = 30) => request<any>(`/trust-scores/${assetId}/history?days=${days}`),

  generateReport: (assetId: string, format = 'html') => request<any>('/reports/generate', { method: 'POST', body: JSON.stringify({ asset_id: assetId, format }) }),
  previewReport: (assetId: string) => request<any>(`/reports/preview/${assetId}`),

  getCurrentUser: () => request<UserProfile>('/users/me'),
  getUsers: () => request<UserProfile[]>('/users'),
  updateUser: (userId: string, data: { role: ApiRole }) => request<UserProfile>(`/users/${userId}/role`, put(data)),

  getClassificationScans: (params?: { asset_id?: string; category?: string; min_confidence?: number; cursor?: string; limit?: number }) =>
    request<CursorPage<Classification>>(`/classification/scans${query(params)}`),
  triggerClassificationScan: (assetId: string) =>
    request<ClassificationScan>('/classification/scan', post({ asset_id: assetId })),
  getClassificationLabels: () => request<SensitivityLabel[]>('/classification/labels'),
  getComplianceReport: () => request<ComplianceMapping[]>('/classification/compliance'),
  updateClassificationLabel: (columnId: string, data: { label_id: string; confidence?: number }) =>
    request<Classification>(`/classification/labels/${columnId}`, post(data)),

  getLineageGraph: () => request<LineageGraph>('/lineage/graph'),
  getLineageImpact: (assetId: string) => request<ImpactNode[]>(`/lineage/impact/${assetId}`),
  getLineageUpstream: (assetId: string) => request<ImpactNode[]>(`/lineage/upstream/${assetId}`),
  ingestOpenLineageEvent: (event: OpenLineageEvent) => request<LineageIngestResult>('/lineage/events', post(event)),

  getAuditLog: (params?: {
    user_id?: string; action?: string; resource_type?: string; start_date?: string; end_date?: string; cursor?: string; limit?: number
  }) => request<CursorPage<AuditEvent>>(`/audit${query(params)}`),

  getDomains: () => request<CursorPage<Domain>>('/domains'),
  getDomainDetail: (domainId: string) => request<DomainDetail>(`/domains/${domainId}`),
  createDomain: (data: DomainInput) => request<Domain>('/domains', post(data)),
  updateDomain: (domainId: string, data: Partial<DomainInput>) => request<Domain>(`/domains/${domainId}`, put(data)),
  getDomainHealth: (domainId: string) => request<DomainHealth>(`/domains/${domainId}/health`),

  getAssetSchemaChanges: (assetId: string) => request<CursorPage<SchemaChange>>(`/assets/${assetId}/schema-changes`),
  acknowledgeSchemaChange: (assetId: string, changeId: string) =>
    request<SchemaChange>(`/assets/${assetId}/schema-changes/${changeId}/acknowledge`, post()),
  getLatestProfile: (assetId: string) => request<ProfileSnapshot>(`/assets/${assetId}/profile/latest`),
  getIncidentEvents: (id: string) => request<{ id: string; event_type: string; created_at: string }[]>(`/incidents/${id}/events`),
  getRuleResults: (ruleId: string) => request<{ status: string; created_at: string }[]>(`/rules/${ruleId}/results`),
  getAssetDrift: (assetId: string) => request<DriftReport>(`/assets/${assetId}/drift`),

  executeRule: (ruleId: string) => request<RuleExecution>(`/rules/${ruleId}/execute`, post()),
  exportRulesAsGX: (assetId: string) => request<Record<string, unknown>>(`/rules/export/gx${query({ asset_id: assetId })}`),
}
