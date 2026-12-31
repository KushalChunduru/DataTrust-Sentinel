const BASE = '/api/v1'

export interface CursorPage<T> {
  items: T[]
  next_cursor: string | null
  has_more: boolean
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    throw new Error(`API ${res.status}: ${text}`)
  }
  if (res.status === 204) return undefined as T
  return res.json()
}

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

  listAnomalies: (params?: { severity?: string; status?: string; limit?: number }) => {
    const q = new URLSearchParams()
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

  acknowledgeAnomaly: (id: string) => request<any>(`/anomalies/${id}/acknowledge`, { method: 'PATCH' }),

  updateSource: (id: string, body: any) => request<any>(`/sources/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  deleteSource: (id: string) => request<void>(`/sources/${id}`, { method: 'DELETE' }),

  listAlertChannels: (limit = 50) => request<CursorPage<any>>(`/alerts/channels?limit=${limit}`),
  createAlertChannel: (body: any) => request<any>('/alerts/channels', { method: 'POST', body: JSON.stringify(body) }),
  deleteAlertChannel: (id: string) => request<void>(`/alerts/channels/${id}`, { method: 'DELETE' }),

  listProfilingRuns: (limit = 50) => request<CursorPage<any>>(`/profiling/runs?limit=${limit}`),

  listSchedulerJobs: () => request<any>('/scheduler/jobs'),

  triggerProfiling: (body: any) => request<any>('/profiling/runs', { method: 'POST', body: JSON.stringify(body) }),

  uploadCsv: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return fetch(`${BASE}/upload/csv`, { method: 'POST', body: formData }).then(async (res) => {
      if (!res.ok) throw new Error(`Upload failed: ${res.status}`)
      return res.json()
    })
  },

  getTrustScore: (assetId: string) => request<any>(`/trust-scores/${assetId}`),
  getTrustScoreHistory: (assetId: string, days = 30) => request<any>(`/trust-scores/${assetId}/history?days=${days}`),

  generateReport: (assetId: string, format = 'html') => request<any>('/reports/generate', { method: 'POST', body: JSON.stringify({ asset_id: assetId, format }) }),
  previewReport: (assetId: string) => request<any>(`/reports/preview/${assetId}`),

  listUsers: () => request<CursorPage<any>>('/users?limit=50'),
}
