import { useEffect, useState } from 'react'
import { api } from './client'
import type { Anomaly, Asset, ClassificationResult, ColumnProfile, QualityRule, SensitivityLabel } from '../data/types'
import { anomalies, assets, classificationResults, columnProfiles, qualityRules } from '../data/mockData'

export interface AssetDetailData {
  asset: Asset
  cols: ColumnProfile[]
  rules: QualityRule[]
  anomalyList: Anomaly[]
  classifications: ClassificationResult[]
  /** Bundled sample data, not from the API. */
  isSample: boolean
}

const capitalise = <T extends string>(value: string) => (value.charAt(0).toUpperCase() + value.slice(1)) as T

function fromSamples(id: string): AssetDetailData | null {
  const asset = assets.find(a => a.id === id)
  if (!asset) return null
  return {
    isSample: true,
    asset,
    cols: columnProfiles.filter(c => c.assetId === id),
    rules: qualityRules.filter(r => r.assetId === id),
    anomalyList: anomalies.filter(a => a.assetId === id),
    classifications: classificationResults.filter(c => c.assetId === id),
  }
}

/** Every section except the asset itself is optional: a new asset has no profile, and roles differ. */
async function fromApi(id: string): Promise<AssetDetailData> {
  const raw = await api.getAsset(id)
  const [columns, profile, history, rules, found, scans, sources] = await Promise.all([
    api.getAssetColumns(id).catch(() => []),
    api.getLatestProfile(id).catch(() => null),
    api.getTrustScoreHistory(id).catch(() => null),
    api.listRules({ asset_id: id, limit: 100 }).catch(() => null),
    api.listAnomalies({ asset_id: id }).catch(() => null),
    api.getClassificationScans({ asset_id: id }).catch(() => null),
    api.listSources(100).catch(() => null),
  ])
  const results = await Promise.all(
    (rules?.items ?? []).map(rule => api.getRuleResults(rule.id).catch(() => [])),
  )

  const source = sources?.items.find(s => s.id === raw.source_id)
  const columnName = new Map<string, string>(columns.map(c => [c.id, c.name]))
  const stats = new Map((profile?.profile.columns ?? []).map(c => [c.column_name, c]))
  const trend: number[] = (history?.history ?? []).map((p: { score: number }) => Math.round(p.score))
  const score = trend[trend.length - 1] ?? Math.round((raw.quality_score ?? 0) * 100)

  const asset: Asset = {
    id,
    name: raw.name,
    fullName: raw.fully_qualified_name,
    sourceId: raw.source_id,
    sourceName: source?.name ?? '—',
    sourceType: source?.source_type ?? '—',
    database: '',
    schema: '',
    type: raw.asset_type,
    domain: raw.domain ?? '—',
    trustScore: score,
    trustScoreTrend: trend,
    rowCount: raw.row_count ?? 0,
    columnCount: columns.length,
    sensitivityLabel: 'Internal',
    lastProfiled: profile?.captured_at ?? raw.updated_at,
    owner: '—',
    tags: raw.tags ?? [],
  }

  return {
    isSample: false,
    asset,
    cols: columns.map(c => {
      const s = stats.get(c.name)
      return {
        id: c.id,
        assetId: id,
        name: c.name,
        dataType: c.data_type,
        nullPercent: s?.null_pct ?? 0,
        distinctCount: s?.distinct_count ?? 0,
        min: s?.min ?? null,
        max: s?.max ?? null,
        mean: s?.mean ?? null,
        stddev: s?.stddev ?? null,
        topValues: [],
        histogram: [],
        sensitivityLabel: (c.sensitivity_label ?? 'Internal') as SensitivityLabel,
        piiType: null,
        piiConfidence: null,
      }
    }),
    rules: (rules?.items ?? []).map((rule, i) => {
      const runs: { status: string; created_at: string }[] = results[i]
      return {
        id: rule.id,
        name: rule.name,
        type: rule.is_auto_generated ? 'ai-suggested' : 'custom',
        category: rule.rule_type,
        dimension: '—',
        severity: capitalise(rule.severity),
        definition: rule.description ?? '',
        assetId: id,
        assetName: raw.name,
        columnName: columnName.get(rule.column_id) ?? null,
        lastResult: capitalise(runs[0]?.status ?? '—'),
        lastRun: runs[0]?.created_at ?? '',
        passRate: runs.length ? Math.round((runs.filter(r => r.status === 'pass').length / runs.length) * 100) : 0,
        isActive: rule.enabled,
      }
    }),
    anomalyList: (found?.items ?? []).map(a => ({
      id: a.id,
      assetId: id,
      assetName: raw.name,
      columnName: columnName.get(a.column_id) ?? null,
      metricName: a.metric_name,
      severity: capitalise(a.severity),
      detectedAt: a.detected_at,
      expectedValue: a.expected_value ?? 0,
      actualValue: a.actual_value,
      explanation: a.description,
      feedback: null,
      status: a.status === 'open' ? 'Active' : 'Resolved',
      rootCauses: [],
    })),
    classifications: (scans?.items ?? []).map(c => ({
      id: c.id,
      assetId: id,
      assetName: raw.name,
      columnName: c.column_name ?? '—',
      detectedType: c.detected_type ?? '—',
      confidence: c.confidence,
      sensitivityLabel: (c.sensitivity_label ?? 'Internal') as SensitivityLabel,
      regulations: [],
      maskedSample: '—',
    })),
  }
}

export function useAssetDetail(id = ''): { data: AssetDetailData | null; loading: boolean } {
  const [state, setState] = useState<{ data: AssetDetailData | null; loading: boolean }>({ data: null, loading: true })

  useEffect(() => {
    let cancelled = false
    const sample = fromSamples(id)
    if (sample) {
      setState({ data: sample, loading: false })
      return
    }
    setState({ data: null, loading: true })
    fromApi(id)
      .then(data => !cancelled && setState({ data, loading: false }))
      .catch(() => !cancelled && setState({ data: null, loading: false }))
    return () => { cancelled = true }
  }, [id])

  return state
}
