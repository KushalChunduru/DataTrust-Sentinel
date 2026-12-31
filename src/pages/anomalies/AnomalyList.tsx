import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { Wifi, WifiOff } from 'lucide-react'
import { api } from '../../api/client'
import { anomalies as mockAnomalies } from '../../data/mockData'
import StatusBadge from '../../components/StatusBadge'

export default function AnomalyList({ filter }: { filter?: 'active' | 'history' | 'feedback' }) {
  const [live, setLive] = useState(false)
  const [apiAnomalies, setApiAnomalies] = useState<any[]>([])
  const [assetMap, setAssetMap] = useState<Record<string, string>>({})

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const params: any = { limit: 100 }
        if (filter === 'active') params.status = 'open'
        const [anomalyRes, assetRes] = await Promise.all([
          api.listAnomalies(params),
          api.listAssets({ limit: 200 })
        ])
        if (cancelled) return
        const aMap: Record<string, string> = {}
        for (const a of assetRes.items) aMap[a.id] = a.fully_qualified_name || a.name
        setAssetMap(aMap)
        if (anomalyRes.items.length > 0) {
          setLive(true)
          setApiAnomalies(anomalyRes.items)
        }
      } catch { /* fallback */ }
    }
    load()
    return () => { cancelled = true }
  }, [filter])

  let list: any[]
  if (live && apiAnomalies.length > 0) {
    list = apiAnomalies
  } else {
    list = mockAnomalies
    if (filter === 'active') list = mockAnomalies.filter(a => a.status === 'Active')
    if (filter === 'feedback') list = mockAnomalies.filter(a => a.feedback !== null)
  }

  const title = filter === 'active' ? 'Active Anomalies' : filter === 'feedback' ? 'Feedback' : 'Anomaly History'

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-charcoal">{title} ({list.length})</h1>
        <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
          {live ? <Wifi size={14} /> : <WifiOff size={14} />}
          {live ? 'Live data' : 'Demo data'}
        </div>
      </div>
      <div className="bg-white rounded-card shadow-sm border border-gray-100 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-light-grey border-b border-gray-200">
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Asset</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Metric</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Severity</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Expected</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Actual</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Status</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Detected</th>
            </tr>
          </thead>
          <tbody>
            {list.map((a: any) => {
              const assetName = a.assetName ?? a.asset_name ?? assetMap[a.asset_id] ?? '—'
              const colName = a.columnName ?? a.column_name
              const metric = a.metricName ?? a.metric_name ?? a.severity
              const expected = a.expectedValue ?? a.expected_value ?? '—'
              const actual = a.actualValue ?? a.actual_value ?? '—'
              const detected = a.detectedAt ?? a.detected_at ?? a.created_at
              return (
                <tr key={a.id} className="border-b border-gray-50 hover:bg-light-grey/50">
                  <td className="px-4 py-3">
                    <Link to={`/anomalies/${a.id}`} className="font-medium text-charcoal hover:text-fujitsu-red">
                      {assetName}{colName ? `.${colName}` : ''}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-dark-grey">{metric}</td>
                  <td className="px-4 py-3"><StatusBadge status={a.severity} variant="pill" /></td>
                  <td className="px-4 py-3 font-mono text-dark-grey">{expected}</td>
                  <td className="px-4 py-3 font-mono text-error font-medium">{actual}</td>
                  <td className="px-4 py-3"><StatusBadge status={a.status} variant="pill" /></td>
                  <td className="px-4 py-3 text-medium-grey">{new Date(detected).toLocaleString()}</td>
                </tr>
              )
            })}
            {list.length === 0 && (
              <tr><td colSpan={7} className="px-4 py-8 text-center text-medium-grey">No anomalies found</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
