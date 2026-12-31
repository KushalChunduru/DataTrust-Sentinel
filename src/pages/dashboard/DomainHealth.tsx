import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { domainHealth } from '../../data/mockData'
import Page, { Card } from '../../components/Page'
import TrustScoreBadge from '../../components/TrustScoreBadge'

interface DomainCard {
  id: string
  name: string
  owner: string
  score: number | null
  assets: number
  alerts: number
  dimensions: { name: string; score: number | null }[]
}

const sample: DomainCard[] = domainHealth.map(d => ({
  id: d.id, name: d.name, owner: d.owner, score: d.trustScore, assets: d.assetCount, alerts: d.alertCount,
  dimensions: Object.entries(d.dimensions).map(([name, score]) => ({ name, score })),
}))

async function load(): Promise<DomainCard[]> {
  const domains = (await api.getDomains()).items
  return Promise.all(domains.map(async d => {
    const [detail, health] = await Promise.all([api.getDomainDetail(d.id), api.getDomainHealth(d.id)])
    return {
      id: d.id, name: d.name, owner: d.owner, assets: detail.asset_count, alerts: health.active_anomalies,
      score: detail.trust_score === null ? null : Math.round(detail.trust_score),
      dimensions: detail.dimensions.map(x => ({ name: x.name, score: x.score === null ? null : Math.round(x.score) })),
    }
  }))
}

export default function DomainHealth() {
  const { data, live, loading, error } = useLive(load, sample)
  return (
    <Page title="Domain Health" live={live} loading={loading} error={error}>
      {data?.length === 0 && <p className="text-sm text-medium-grey">No domains are defined.</p>}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
        {(data ?? []).map(d => (
          <Card key={d.id} className="p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-semibold text-charcoal">{d.name}</h2>
              {d.score !== null && <TrustScoreBadge score={d.score} size="sm" showLabel={false} />}
            </div>
            <dl className="space-y-1.5">
              {d.dimensions.map(x => (
                <div key={x.name} className="flex items-center gap-2 text-xs">
                  <dt className="w-24 capitalize text-dark-grey">{x.name}</dt>
                  <dd className="flex-1 flex items-center gap-2">
                    <span className="flex-1 h-1.5 bg-light-grey rounded">
                      <span className="block h-full bg-fujitsu-red rounded" style={{ width: `${x.score ?? 0}%` }} />
                    </span>
                    <span className="w-10 text-right font-mono" title={x.score === null ? 'No rules measure this dimension' : undefined}>
                      {x.score ?? '—'}
                    </span>
                  </dd>
                </div>
              ))}
            </dl>
            <div className="flex justify-between text-xs text-dark-grey mt-3">
              <span>{d.assets} assets</span>
              <span>{d.alerts} alerts</span>
              <span>{d.owner}</span>
            </div>
          </Card>
        ))}
      </div>
    </Page>
  )
}
