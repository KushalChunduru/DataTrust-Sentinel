import { useState, useEffect } from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { Wifi, WifiOff, Activity, Cpu, HardDrive, Clock, CheckCircle, XCircle } from 'lucide-react'
import { api } from '../../api/client'
import StatusBadge from '../../components/StatusBadge'

const latencyData = Array.from({ length: 24 }, (_, i) => ({
  hour: `${i}:00`,
  p50: 80 + Math.random() * 40,
  p95: 150 + Math.random() * 60,
  p99: 300 + Math.random() * 200,
}))

export default function PlatformHealth() {
  const [live, setLive] = useState(false)
  const [apiStatus, setApiStatus] = useState<string>('—')
  const [dbStatus, setDbStatus] = useState<string>('—')
  const [sources, setSources] = useState<any[]>([])
  const [schedulerJobs, setSchedulerJobs] = useState<any[]>([])

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const [health, ready, src] = await Promise.all([
          api.health(),
          api.healthReady().catch(() => null),
          api.listSources(100).catch(() => ({ items: [] })),
        ])
        if (cancelled) return
        setLive(true)
        setApiStatus(health.status)
        if (ready) setDbStatus(ready.checks?.database ?? '—')
        setSources(src.items)

        const jobs = await api.listSchedulerJobs().catch(() => [])
        if (!cancelled) setSchedulerJobs(Array.isArray(jobs) ? jobs : (jobs as any)?.jobs ?? [])
      } catch { /* fallback */ }
    }
    load()
    return () => { cancelled = true }
  }, [])

  const metrics = [
    { label: 'API Status', value: live ? (apiStatus === 'ok' ? 'Healthy' : apiStatus) : '—', icon: Clock, status: live && apiStatus === 'ok' ? 'Healthy' : 'Unknown', color: apiStatus === 'ok' ? 'text-success' : 'text-medium-grey' },
    { label: 'Database', value: live ? (dbStatus === 'ok' ? 'Connected' : dbStatus) : '—', icon: Cpu, status: dbStatus === 'ok' ? 'ok' : 'unknown', color: dbStatus === 'ok' ? 'text-success' : 'text-medium-grey' },
    { label: 'Sources', value: live ? sources.length : '—', icon: Activity, status: 'Normal', color: 'text-info' },
    { label: 'Scheduler Jobs', value: live ? schedulerJobs.length : '—', icon: HardDrive, status: 'Normal', color: 'text-info' },
  ]

  const connectorHealth = live && sources.length > 0
    ? sources.map((s: any) => ({
        name: s.name,
        status: s.status ?? 'Connected',
        type: s.source_type ?? s.type ?? '—',
        lastCheck: s.updated_at ? new Date(s.updated_at).toLocaleString() : '—',
      }))
    : [
        { name: 'Production Postgres', status: 'Connected', type: 'PostgreSQL', lastCheck: '30s ago' },
        { name: 'Analytics Snowflake', status: 'Connected', type: 'Snowflake', lastCheck: '1m ago' },
        { name: 'Marketing BigQuery', status: 'Connected', type: 'BigQuery', lastCheck: '1m ago' },
        { name: 'Data Lake S3', status: 'Connected', type: 'S3', lastCheck: '30s ago' },
        { name: 'Legacy Oracle', status: 'Error', type: 'Oracle', lastCheck: '17h ago' },
      ]

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-charcoal">Platform Health</h1>
        <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
          {live ? <Wifi size={14} /> : <WifiOff size={14} />}
          {live ? 'Live API' : 'Demo'}
        </div>
      </div>

      <div className="grid grid-cols-4 gap-4">
        {metrics.map(m => (
          <div key={m.label} className="bg-white rounded-card p-4 shadow-sm border border-gray-100">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-dark-grey">{m.label}</span>
              <m.icon size={18} className={m.color} />
            </div>
            <p className="text-2xl font-bold text-charcoal">{m.value}</p>
            <div className="flex items-center gap-1 mt-1">
              {m.status === 'Healthy' || m.status === 'ok' ? <CheckCircle size={12} className="text-success" /> : <XCircle size={12} className="text-medium-grey" />}
              <p className="text-xs text-success">{m.status}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="bg-white rounded-card p-5 shadow-sm border border-gray-100">
        <h2 className="text-sm font-semibold text-charcoal mb-3">API Latency (24h)</h2>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={latencyData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
            <XAxis dataKey="hour" tick={{ fontSize: 9 }} interval={3} />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip />
            <Bar dataKey="p50" fill="#00875A" radius={[2, 2, 0, 0]} name="p50" />
            <Bar dataKey="p95" fill="#FFAB00" radius={[2, 2, 0, 0]} name="p95" />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="bg-white rounded-card shadow-sm border border-gray-100 overflow-hidden">
        <div className="p-4 border-b border-gray-100">
          <h2 className="text-sm font-semibold text-charcoal">Connector Health</h2>
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-light-grey">
              <th className="text-left px-4 py-2 font-medium text-dark-grey">Connector</th>
              <th className="text-left px-4 py-2 font-medium text-dark-grey">Type</th>
              <th className="text-left px-4 py-2 font-medium text-dark-grey">Status</th>
              <th className="text-left px-4 py-2 font-medium text-dark-grey">Last Check</th>
            </tr>
          </thead>
          <tbody>
            {connectorHealth.map((c: any) => (
              <tr key={c.name} className="border-b border-gray-50">
                <td className="px-4 py-2 font-medium text-charcoal">{c.name}</td>
                <td className="px-4 py-2 text-dark-grey">{c.type}</td>
                <td className="px-4 py-2"><StatusBadge status={c.status} /></td>
                <td className="px-4 py-2 text-medium-grey">{c.lastCheck}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
