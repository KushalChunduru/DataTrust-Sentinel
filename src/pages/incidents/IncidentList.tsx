import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { Wifi, WifiOff } from 'lucide-react'
import { api } from '../../api/client'
import { incidents as mockIncidents } from '../../data/mockData'
import { useUserNames } from '../../api/useUserNames'
import StatusBadge from '../../components/StatusBadge'

export default function IncidentList({ filter }: { filter?: 'active' | 'resolved' }) {
  const [live, setLive] = useState(false)
  const [apiIncidents, setApiIncidents] = useState<any[]>([])

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const params: any = { limit: 100 }
        if (filter === 'active') params.status = 'open'
        if (filter === 'resolved') params.status = 'resolved'
        const res = await api.listIncidents(params)
        if (cancelled) return
        setLive(true)
        setApiIncidents(res.items)
      } catch { /* fallback */ }
    }
    load()
    return () => { cancelled = true }
  }, [filter])

  const userName = useUserNames()

  let list: any[]
  if (live) {
    list = apiIncidents.map((i: any) => ({
      id: i.id,
      title: i.title,
      severity: i.severity,
      status: i.status,
      assignee: i.assigned_to ? userName(i.assigned_to) : '—',
      assetName: '—',
      sloImpact: false,
      createdAt: i.created_at,
      description: i.description,
    }))
  } else {
    list = mockIncidents
    if (filter === 'active') list = mockIncidents.filter(i => i.status !== 'Resolved')
    if (filter === 'resolved') list = mockIncidents.filter(i => i.status === 'Resolved')
  }

  const title = filter === 'resolved' ? 'Resolved Incidents' : 'Active Incidents'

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
              <th className="text-left px-4 py-3 font-medium text-dark-grey">ID</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Title</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Severity</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Status</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Assignee</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Asset</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">SLO Impact</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Created</th>
            </tr>
          </thead>
          <tbody>
            {list.map((inc: any) => (
              <tr key={inc.id} className="border-b border-gray-50 hover:bg-light-grey/50">
                <td className="px-4 py-3">
                  <Link to={`/incidents/${inc.id}`} className="font-mono text-fujitsu-red hover:underline">{typeof inc.id === 'string' && inc.id.length > 8 ? inc.id.slice(0, 8) : inc.id}</Link>
                </td>
                <td className="px-4 py-3 font-medium text-charcoal max-w-xs truncate">{inc.title}</td>
                <td className="px-4 py-3"><StatusBadge status={inc.severity} variant="pill" /></td>
                <td className="px-4 py-3"><StatusBadge status={inc.status} variant="pill" /></td>
                <td className="px-4 py-3 text-dark-grey">{inc.assignee}</td>
                <td className="px-4 py-3 text-dark-grey">{inc.assetName}</td>
                <td className="px-4 py-3">{inc.sloImpact ? <span className="text-xs bg-red-100 text-red-800 px-2 py-0.5 rounded">SLO Breach</span> : <span className="text-medium-grey">—</span>}</td>
                <td className="px-4 py-3 text-medium-grey">{new Date(inc.createdAt ?? inc.created_at).toLocaleString()}</td>
              </tr>
            ))}
            {list.length === 0 && (
              <tr><td colSpan={8} className="px-4 py-8 text-center text-medium-grey">No incidents found</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
