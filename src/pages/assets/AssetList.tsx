import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { Search, Wifi, WifiOff } from 'lucide-react'
import { api } from '../../api/client'
import { assets as mockAssets, dataSources } from '../../data/mockData'
import TrustScoreBadge from '../../components/TrustScoreBadge'
import SensitivityBadge from '../../components/SensitivityBadge'

export default function AssetList() {
  const [search, setSearch] = useState('')
  const [domainFilter, setDomainFilter] = useState('')
  const [sourceFilter, setSourceFilter] = useState('')
  const [live, setLive] = useState(false)
  const [apiAssets, setApiAssets] = useState<any[]>([])
  const [apiSources, setApiSources] = useState<any[]>([])

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const [astRes, srcRes] = await Promise.all([
          api.listAssets({ limit: 100 }),
          api.listSources(100),
        ])
        if (cancelled) return
        if (astRes.items.length > 0 || srcRes.items.length > 0) {
          setLive(true)
          setApiAssets(astRes.items)
          setApiSources(srcRes.items)
        }
      } catch { /* fallback to mock */ }
    }
    load()
    return () => { cancelled = true }
  }, [])

  const assets = live && apiAssets.length > 0 ? apiAssets.map((a: any) => ({
    id: a.id,
    name: a.name,
    fullName: a.fully_qualified_name ?? a.name,
    sourceName: a.source_id ? (apiSources.find((s: any) => s.id === a.source_id)?.name ?? '—') : '—',
    domain: a.domain ?? '—',
    trustScore: Math.round((a.quality_score ?? 0) * 100),
    sensitivityLabel: a.sensitivity_label ?? 'Internal',
    rowCount: a.row_count ?? 0,
    columnCount: a.column_count ?? 0,
    type: a.asset_type ?? 'table',
    lastProfiled: a.last_profiled_at ?? a.updated_at ?? a.created_at,
  })) : mockAssets

  const sources = live && apiSources.length > 0
    ? apiSources.map((s: any) => s.name)
    : dataSources.map(s => s.name)

  const domains = [...new Set(assets.map((a: any) => a.domain))]

  const filtered = assets.filter((a: any) => {
    if (search && !a.fullName.toLowerCase().includes(search.toLowerCase()) && !a.name.toLowerCase().includes(search.toLowerCase())) return false
    if (domainFilter && a.domain !== domainFilter) return false
    if (sourceFilter && a.sourceName !== sourceFilter) return false
    return true
  })

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-charcoal">Assets ({filtered.length})</h1>
        <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
          {live ? <Wifi size={14} /> : <WifiOff size={14} />}
          {live ? 'Live data' : 'Demo data'}
        </div>
      </div>

      <div className="flex gap-3 items-center">
        <div className="relative flex-1 max-w-md">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-medium-grey" />
          <input
            type="text"
            placeholder="Search assets..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="w-full pl-9 pr-4 py-2 text-sm border border-gray-200 rounded-input bg-white focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20"
          />
        </div>
        <select value={domainFilter} onChange={e => setDomainFilter(e.target.value)} className="text-sm border border-gray-200 rounded-input px-3 py-2 bg-white">
          <option value="">All Domains</option>
          {domains.map(d => <option key={d} value={d}>{d}</option>)}
        </select>
        <select value={sourceFilter} onChange={e => setSourceFilter(e.target.value)} className="text-sm border border-gray-200 rounded-input px-3 py-2 bg-white">
          <option value="">All Sources</option>
          {sources.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      <div className="bg-white rounded-card shadow-sm border border-gray-100 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-light-grey border-b border-gray-200">
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Asset</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Source</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Domain</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Trust Score</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Sensitivity</th>
              <th className="text-right px-4 py-3 font-medium text-dark-grey">Rows</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Last Profiled</th>
            </tr>
          </thead>
          <tbody>
            {filtered.slice(0, 30).map((a: any) => (
              <tr key={a.id} className="border-b border-gray-50 hover:bg-light-grey/50">
                <td className="px-4 py-3">
                  <Link to={`/assets/${a.id}`} className="text-sm font-medium text-charcoal hover:text-fujitsu-red">
                    {a.fullName}
                  </Link>
                  <p className="text-xs text-medium-grey">{a.type}</p>
                </td>
                <td className="px-4 py-3 text-sm text-dark-grey">{a.sourceName}</td>
                <td className="px-4 py-3 text-sm text-dark-grey">{a.domain}</td>
                <td className="px-4 py-3"><TrustScoreBadge score={a.trustScore} size="sm" /></td>
                <td className="px-4 py-3"><SensitivityBadge label={a.sensitivityLabel} /></td>
                <td className="px-4 py-3 text-right text-sm font-mono text-dark-grey">{(a.rowCount ?? 0).toLocaleString()}</td>
                <td className="px-4 py-3 text-sm text-medium-grey">{new Date(a.lastProfiled).toLocaleDateString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
