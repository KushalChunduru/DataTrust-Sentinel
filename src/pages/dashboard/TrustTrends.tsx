import { LineChart, Line, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer, CartesianGrid } from 'recharts'
import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { domainHealth } from '../../data/mockData'
import Page, { Card } from '../../components/Page'

const colors = ['#E4002B', '#0065FF', '#00875A', '#FFAB00', '#DE350B', '#9333EA', '#06B6D4', '#F97316']

interface Trends {
  domains: string[]
  points: Record<string, number | string>[]
}

const sample: Trends = {
  domains: domainHealth.map(d => d.name),
  points: Array.from({ length: 30 }, (_, i) => ({
    day: `Dec ${i + 1}`,
    ...Object.fromEntries(domainHealth.map((d, n) => [d.name, Math.round(d.trustScore + Math.sin(i / 5 + n) * 5)])),
  })),
}

async function load(): Promise<Trends> {
  const domains = (await api.getDomains()).items
  const details = await Promise.all(domains.map(d => api.getDomainDetail(d.id)))
  const byDate = new Map<string, Record<string, number | string>>()
  for (const detail of details) {
    for (const point of detail.trend) {
      const row = byDate.get(point.date) ?? { day: point.date.slice(5) }
      row[detail.name] = Math.round(point.trust_score)
      byDate.set(point.date, row)
    }
  }
  return {
    domains: details.map(d => d.name),
    points: [...byDate.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, row]) => row),
  }
}

export default function TrustTrends() {
  const { data, live, loading, error } = useLive(load, sample)
  return (
    <Page title="Trust Score Trends" live={live} loading={loading} error={error}>
      <Card className="p-5">
        {data && data.points.length === 0 ? (
          <p className="text-sm text-medium-grey">No trust score history has been recorded yet.</p>
        ) : (
          <ResponsiveContainer width="100%" height={400}>
            <LineChart data={data?.points ?? []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="day" tick={{ fontSize: 10 }} interval={4} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
              <Tooltip />
              <Legend />
              {(data?.domains ?? []).map((name, i) => (
                <Line key={name} type="monotone" dataKey={name} stroke={colors[i % colors.length]} strokeWidth={2} dot={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        )}
      </Card>
    </Page>
  )
}
