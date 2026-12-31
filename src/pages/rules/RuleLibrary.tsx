import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Wifi, WifiOff } from 'lucide-react'
import { api } from '../../api/client'
import { qualityRules as mockRules } from '../../data/mockData'
import StatusBadge from '../../components/StatusBadge'

export default function RuleLibrary() {
  const navigate = useNavigate()
  const [typeFilter, setTypeFilter] = useState('')
  const [dimFilter, setDimFilter] = useState('')
  const [live, setLive] = useState(false)
  const [apiRules, setApiRules] = useState<any[]>([])
  const [assetMap, setAssetMap] = useState<Record<string, string>>({})

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const [res, assetRes] = await Promise.all([
          api.listRules({ limit: 100 }),
          api.listAssets({ limit: 200 })
        ])
        if (cancelled) return
        const aMap: Record<string, string> = {}
        for (const a of assetRes.items) aMap[a.id] = a.fully_qualified_name || a.name
        setAssetMap(aMap)
        if (res.items.length > 0) {
          setLive(true)
          setApiRules(res.items)
        }
      } catch { /* fallback */ }
    }
    load()
    return () => { cancelled = true }
  }, [])

  const rules = live && apiRules.length > 0 ? apiRules.map((r: any) => ({
    id: r.id,
    name: r.name,
    type: r.rule_type ?? 'custom',
    dimension: r.parameters?.dimension ?? '—',
    severity: r.severity ?? 'medium',
    assetName: assetMap[r.asset_id] ?? r.asset_id ?? '—',
    lastResult: 'pass',
    passRate: 100,
    isActive: r.is_active ?? true,
    category: r.category ?? '—',
  })) : mockRules

  const dimensions = [...new Set(rules.map(r => r.dimension))]
  const types = live ? [...new Set(rules.map(r => r.type))] : ['built-in', 'custom', 'ai-suggested']

  const filtered = rules.filter(r => {
    if (typeFilter && r.type !== typeFilter) return false
    if (dimFilter && r.dimension !== dimFilter) return false
    return true
  })

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold text-charcoal">Rule Library ({filtered.length})</h1>
          <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
            {live ? <Wifi size={14} /> : <WifiOff size={14} />}
            {live ? 'Live' : 'Demo'}
          </div>
        </div>
        <button onClick={() => navigate('/rules/custom-rules')} className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover">+ New Rule</button>
      </div>

      <div className="flex gap-3">
        <select value={typeFilter} onChange={e => setTypeFilter(e.target.value)} className="text-sm border border-gray-200 rounded-input px-3 py-2 bg-white">
          <option value="">All Types</option>
          {types.map(t => <option key={t} value={t}>{t}</option>)}
        </select>
        <select value={dimFilter} onChange={e => setDimFilter(e.target.value)} className="text-sm border border-gray-200 rounded-input px-3 py-2 bg-white">
          <option value="">All Dimensions</option>
          {dimensions.map(d => <option key={d} value={d}>{d}</option>)}
        </select>
      </div>

      <div className="bg-white rounded-card shadow-sm border border-gray-100 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-light-grey border-b border-gray-200">
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Rule Name</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Asset</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Type</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Dimension</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Severity</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Last Result</th>
              <th className="text-right px-4 py-3 font-medium text-dark-grey">Pass Rate</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Active</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r: any) => (
              <tr key={r.id} className="border-b border-gray-50 hover:bg-light-grey/50">
                <td className="px-4 py-3 font-medium text-charcoal">{r.name}</td>
                <td className="px-4 py-3 text-dark-grey">{r.assetName}</td>
                <td className="px-4 py-3"><StatusBadge status={r.type} variant="pill" /></td>
                <td className="px-4 py-3 text-dark-grey">{r.dimension}</td>
                <td className="px-4 py-3"><StatusBadge status={r.severity} variant="pill" /></td>
                <td className="px-4 py-3"><StatusBadge status={r.lastResult} /></td>
                <td className="px-4 py-3 text-right font-mono">{r.passRate}%</td>
                <td className="px-4 py-3">
                  <span className={`w-3 h-3 rounded-full inline-block ${r.isActive ? 'bg-success' : 'bg-medium-grey'}`} />
                </td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr><td colSpan={8} className="px-4 py-8 text-center text-medium-grey">No rules found</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
