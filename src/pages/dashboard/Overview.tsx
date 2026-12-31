import { Link } from 'react-router-dom'
import { PieChart, Pie, Cell, ResponsiveContainer, XAxis, YAxis, Tooltip, Area, AreaChart } from 'recharts'
import { AlertTriangle, TrendingDown, Activity, Database, ShieldCheck, Bug, Wifi, WifiOff } from 'lucide-react'
import TrustScoreBadge from '../../components/TrustScoreBadge'
import StatusBadge from '../../components/StatusBadge'
import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { assets as mockAssets, anomalies as mockAnomalies, qualityRules as mockRules } from '../../data/mockData'

interface Summary {
  sources: number
  rules: number
  anomalies: number
  scores: { id: string; name: string; detail: string; score: number | null }[]
  trend: { day: string; score: number }[]
  alerts: { id: string; title: string; at: string; severity: string }[]
}

const sample: Summary = {
  sources: 6,
  rules: mockRules.filter(r => r.isActive).length,
  anomalies: mockAnomalies.filter(a => a.status === 'Active').length,
  scores: mockAssets.map(a => ({ id: a.id, name: a.fullName, detail: `${a.domain} · ${a.sourceName}`, score: a.trustScore })),
  trend: Array.from({ length: 30 }, (_, i) => ({ day: `Dec ${i + 1}`, score: Math.round(82 + Math.sin(i / 5) * 3) })),
  alerts: mockAnomalies.filter(a => a.status === 'Active').slice(0, 5).map(a => ({
    id: a.id, title: `${a.assetName} — ${a.metricName}`, at: a.detectedAt, severity: a.severity,
  })),
}

async function load(): Promise<Summary> {
  const [sources, assets, anomalies, rules, domains] = await Promise.all([
    api.listSources(100),
    api.listAssets({ limit: 100 }),
    api.listAnomalies({ status: 'open', limit: 100 }),
    api.listRules({ limit: 100 }),
    api.getDomains(),
  ])
  const details = await Promise.all(domains.items.map(d => api.getDomainDetail(d.id)))
  // The overall trend is the domain trends weighted by how many assets each domain holds.
  const days = new Map<string, { total: number; weight: number }>()
  for (const detail of details) {
    for (const point of detail.trend) {
      const day = days.get(point.date) ?? { total: 0, weight: 0 }
      day.total += point.trust_score * detail.asset_count
      day.weight += detail.asset_count
      days.set(point.date, day)
    }
  }
  return {
    sources: sources.items.length,
    rules: rules.items.filter(r => r.enabled).length,
    anomalies: anomalies.items.length,
    scores: assets.items.map(a => ({
      id: a.id, name: a.fully_qualified_name, detail: a.domain ?? '—',
      score: a.quality_score === null ? null : Math.round(a.quality_score * 100),
    })),
    trend: [...days.entries()].sort(([a], [b]) => a.localeCompare(b))
      .map(([date, d]) => ({ day: date.slice(5), score: Math.round(d.total / Math.max(d.weight, 1)) })),
    alerts: anomalies.items.slice(0, 5).map(a => ({
      id: a.id, title: a.description ?? a.metric_name, at: a.detected_at, severity: a.severity,
    })),
  }
}

export default function Overview() {
  const { data, live, loading, error } = useLive(load, sample)
  if (loading) return <p className="text-sm text-medium-grey">Loading</p>
  if (!data) return <p role="alert" className="text-sm text-error">{error}</p>

  const scored = data.scores.filter((a): a is typeof a & { score: number } => a.score !== null)
  const globalTrustScore = scored.length ? Math.round(scored.reduce((sum, a) => sum + a.score, 0) / scored.length) : '—'
  const donutData = [
    { name: 'Healthy (≥85)', value: scored.filter(a => a.score >= 85).length, color: '#00875A' },
    { name: 'Warning (70-84)', value: scored.filter(a => a.score >= 70 && a.score < 85).length, color: '#FFAB00' },
    { name: 'Critical (<70)', value: scored.filter(a => a.score < 70).length, color: '#DE350B' },
  ]
  const trendData = data.trend
  const lowest = [...scored].sort((a, b) => a.score - b.score).slice(0, 10)
  const recentAlerts = data.alerts

  const stats = [
    { label: 'Data Sources', value: data.sources, icon: Database, color: 'text-info' },
    { label: 'Active Rules', value: data.rules, icon: ShieldCheck, color: 'text-success' },
    { label: 'Assets', value: data.scores.length, icon: Activity, color: 'text-charcoal' },
    { label: 'Open Anomalies', value: data.anomalies, icon: Bug, color: 'text-error' },
  ]

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-charcoal">Dashboard Overview</h1>
        <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
          {live ? <Wifi size={14} /> : <WifiOff size={14} />}
          {live ? 'Live API connected' : 'Using demo data'}
        </div>
      </div>

      <div className="grid grid-cols-4 gap-4">
        {stats.map(s => (
          <div key={s.label} className="bg-white rounded-card p-4 shadow-sm border border-gray-100">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-dark-grey">{s.label}</span>
              <s.icon size={18} className={s.color} />
            </div>
            <p className="text-2xl font-bold text-charcoal">{s.value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-3 gap-6">
        <div className="bg-white rounded-card p-5 shadow-sm border border-gray-100">
          <h2 className="text-sm font-semibold text-charcoal mb-4">Global Trust Score</h2>
          <div className="flex items-center justify-center">
            <div className="relative">
              <ResponsiveContainer width={180} height={180}>
                <PieChart>
                  <Pie data={donutData} cx="50%" cy="50%" innerRadius={55} outerRadius={80} dataKey="value" stroke="none">
                    {donutData.map((entry, i) => (
                      <Cell key={i} fill={entry.color} />
                    ))}
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex items-center justify-center">
                <div className="text-center">
                  <p className="text-3xl font-bold text-charcoal">{globalTrustScore}</p>
                  <p className="text-xs text-medium-grey">/ 100</p>
                </div>
              </div>
            </div>
          </div>
          <div className="flex justify-center gap-4 mt-3">
            {donutData.map(d => (
              <div key={d.name} className="flex items-center gap-1 text-xs">
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: d.color }} />
                <span className="text-dark-grey">{d.value} {d.name.split(' ')[0]}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="col-span-2 bg-white rounded-card p-5 shadow-sm border border-gray-100">
          <h2 className="text-sm font-semibold text-charcoal mb-4">Trust Score Trend (30 Days)</h2>
          <ResponsiveContainer width="100%" height={200}>
            <AreaChart data={trendData}>
              <defs>
                <linearGradient id="scoreGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#E4002B" stopOpacity={0.1} />
                  <stop offset="95%" stopColor="#E4002B" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="day" tick={{ fontSize: 10 }} interval={4} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
              <Tooltip />
              <Area type="monotone" dataKey="score" stroke="#E4002B" fill="url(#scoreGrad)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="bg-white rounded-card p-5 shadow-sm border border-gray-100">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-charcoal flex items-center gap-2">
              <TrendingDown size={16} className="text-error" /> Lowest Trust Assets
            </h2>
            <Link to="/assets" className="text-xs text-fujitsu-red hover:underline">View all</Link>
          </div>
          <div className="space-y-2">
            {lowest.map(a => (
              <Link key={a.id} to={`/assets/${a.id}`} className="flex items-center justify-between py-2 px-3 rounded hover:bg-light-grey">
                <div>
                  <p className="text-sm font-medium text-charcoal">{a.name}</p>
                  <p className="text-xs text-medium-grey">{a.detail}</p>
                </div>
                <TrustScoreBadge score={a.score} size="sm" />
              </Link>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-card p-5 shadow-sm border border-gray-100">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-charcoal flex items-center gap-2">
              <AlertTriangle size={16} className="text-warning" /> Recent Alerts
            </h2>
            <Link to="/anomalies" className="text-xs text-fujitsu-red hover:underline">View all</Link>
          </div>
          <div className="space-y-2">
            {recentAlerts.length === 0 && (
              <p className="text-sm text-medium-grey py-4 text-center">No active anomalies</p>
            )}
            {recentAlerts.map(a => (
              <Link key={a.id} to={`/anomalies/${a.id}`} className="flex items-center justify-between py-2 px-3 rounded hover:bg-light-grey">
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-charcoal truncate">{a.title}</p>
                  <p className="text-xs text-medium-grey">{new Date(a.at).toLocaleString()}</p>
                </div>
                <StatusBadge status={a.severity} variant="pill" />
              </Link>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
