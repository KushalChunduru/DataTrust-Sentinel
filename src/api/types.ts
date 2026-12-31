export interface TokenPair {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
}

export type ApiRole = 'admin' | 'steward' | 'engineer' | 'analyst' | 'viewer'

export interface UserProfile {
  id: string
  org_id: string
  email: string
  display_name: string
  avatar_url: string | null
  is_active: boolean
  last_login_at: string | null
  created_at: string
  role: ApiRole
}

export interface Classification {
  id: string
  asset_id: string
  column_id: string
  job_id: string
  label_id: string
  confidence: number
  engine: string
  created_at: string
  asset_name: string | null
  column_name: string | null
  label_name: string | null
  label_category: string | null
  detected_type: string | null
  sensitivity_label: string | null
}

export interface ClassificationScan {
  job_id: string
  status: string
  message: string
}

export interface SensitivityLabel {
  id: string
  org_id: string
  name: string
  category: string
  regulation: string | null
  created_at: string
  column_count: number
}

export interface ComplianceMapping {
  column_id: string
  column_name: string
  asset_name: string
  data_type_detected: string
  sensitivity_category: string
  regulations: string[]
  handling_requirements: Record<string, string | string[]>
  confidence: number
}

export interface ImpactNode {
  asset_id: string
  name: string
  asset_type: string
  hop_distance: number
}

export interface LineageNode {
  id: string
  name: string
  fully_qualified_name: string
  asset_type: string
  quality_score: number | null
  trust_score: number | null
  domain: string | null
}

export interface LineageEdge {
  id: string
  source_asset_id: string
  target_asset_id: string
  edge_type: string
  created_at: string
  job_name: string | null
  job_namespace: string | null
}

export interface LineageGraph {
  nodes: LineageNode[]
  edges: LineageEdge[]
}

export interface OpenLineageDataset {
  namespace: string
  name: string
  facets?: Record<string, unknown>
}

export interface OpenLineageEvent {
  eventType: string
  eventTime: string
  run: { runId: string }
  job: { namespace: string; name: string }
  inputs?: OpenLineageDataset[]
  outputs?: OpenLineageDataset[]
}

export interface LineageIngestResult {
  event_id: string
  created_edges: number
  updated_edges: number
  unresolved_datasets: string[]
}

export interface AuditEvent {
  id: string
  timestamp: string
  actor_id: string
  action: string
  resource_type: string
  resource_id: string
  changes: Record<string, unknown> | null
  ip_address: string | null
  response_status: number | null
}

export interface Domain {
  id: string
  org_id: string
  name: string
  owner: string
  description: string | null
  dimension_weights: Record<string, number>
  created_at: string
  updated_at: string
  trust_score: number | null
  asset_count: number
}

export interface DomainDetail extends Domain {
  dimensions: {
    name: string
    weight: number
    rules_evaluated: number
    rules_passed: number
    score: number | null
  }[]
  assets: {
    id: string
    name: string
    asset_type: string
    criticality: number
    trust_score: number | null
  }[]
  trend: { date: string; trust_score: number }[]
}

export interface DomainHealth {
  domain_id: string
  domain_name: string
  asset_count: number
  passing_rules: number
  total_rules: number
  active_anomalies: number
  avg_trust_score: number | null
  trust_score: number | null
  slo_compliance_pct: number | null
}

export interface DomainInput {
  name: string
  owner: string
  description?: string
  dimension_weights?: Record<string, number>
  asset_ids?: string[]
}

export interface SchemaChange {
  id: string
  asset_id: string
  change_type: string
  severity: string
  column_name: string | null
  detected_at: string
  acknowledged_at: string | null
}

export interface DriftReport {
  asset_id: string
  has_drift: boolean
  summary: Record<string, number>
  columns: {
    column: string
    severity: string
    tests: { test: string; statistic: number; p_value: number | null; severity: string }[]
  }[]
  note?: string
}

export interface RuleExecution {
  status: string
  [detail: string]: unknown
}

export interface SchemaChangeSummary {
  id: string
  asset_id: string
  asset_name: string
  change_type: string
  column_name: string | null
  previous_value: string | null
  current_value: string | null
  severity: string
  detected_at: string
  acknowledged_at: string | null
}

export interface Contract {
  id: string
  asset_id: string
  name: string
}

export interface ContractCompliance {
  contract_id: string
  asset_id: string
  contract_name: string
  freshness_ok: boolean
  freshness_hours_actual: number | null
  freshness_hours_sla: number | null
  trust_score_ok: boolean
  trust_score_actual: number | null
  trust_score_sla: number | null
  completeness_ok: boolean
  completeness_actual: number | null
  validity_ok: boolean
  validity_actual: number | null
  compliance_pct_30d: number | null
  overall_compliant: boolean
}

export interface ProfilingRun {
  id: string
  status: string
  progress_percent: number
  error_message: string | null
  result: Record<string, unknown> | null
  created_at: string
  started_at: string | null
  completed_at: string | null
}

export interface ProfileSnapshot {
  captured_at?: string
  profile: {
    columns?: {
      column_name: string
      null_pct?: number
      unique_count?: number
      min?: string | number
      max?: string | number
      mean?: number
      stddev?: number
    }[]
  }
}
