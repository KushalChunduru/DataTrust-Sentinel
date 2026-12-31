import { useState, type FormEvent } from 'react'
import { api } from '../../api/client'
import { errorText, useLive } from '../../api/useLive'
import { domainHealth } from '../../data/mockData'
import Page, { Card, Table } from '../../components/Page'
import TrustScoreBadge from '../../components/TrustScoreBadge'

interface Row {
  id: string
  name: string
  owner: string
  score: number | null
  assets: number
  alerts: number
  weights: Record<string, number>
}

const sample: Row[] = domainHealth.map(d => ({
  id: d.id, name: d.name, owner: d.owner, score: d.trustScore, assets: d.assetCount, alerts: d.alertCount,
  weights: {},
}))

async function load(): Promise<Row[]> {
  const domains = (await api.getDomains()).items
  return Promise.all(domains.map(async d => ({
    id: d.id, name: d.name, owner: d.owner, assets: d.asset_count, weights: d.dimension_weights,
    score: d.trust_score === null ? null : Math.round(d.trust_score),
    alerts: (await api.getDomainHealth(d.id)).active_anomalies,
  })))
}

// The API requires weights that add up to 1.
const DEFAULT_WEIGHTS = {
  completeness: 0.2, accuracy: 0.2, consistency: 0.15, timeliness: 0.15, uniqueness: 0.15, validity: 0.15,
}

const field = 'px-3 py-2 text-sm border border-gray-200 rounded-input'

export default function Domains() {
  const { data, live, loading, error, reload } = useLive(load, sample)
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [owner, setOwner] = useState('')
  const [message, setMessage] = useState('')

  async function create(event: FormEvent) {
    event.preventDefault()
    try {
      await api.createDomain({ name: name.trim(), owner: owner.trim(), dimension_weights: DEFAULT_WEIGHTS })
      setMessage(`Successfully created ${name.trim()}.`)
      setName('')
      setOwner('')
      setAdding(false)
      reload()
    } catch (e) {
      setMessage(errorText(e))
    }
  }

  return (
    <Page
      title="Domain Management" live={live} loading={loading} error={error}
      actions={live && (
        <button onClick={() => setAdding(!adding)} aria-expanded={adding}
          className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover">
          {adding ? 'Cancel' : '+ Add Domain'}
        </button>
      )}
    >
      {adding && (
        <Card className="p-4">
          <form onSubmit={create} className="flex gap-2 flex-wrap">
            <input required aria-label="Domain name" placeholder="Domain name" value={name} onChange={e => setName(e.target.value)} className={field} />
            <input required aria-label="Owner" placeholder="Owner" value={owner} onChange={e => setOwner(e.target.value)} className={field} />
            <button type="submit" className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input">Create</button>
          </form>
        </Card>
      )}
      {message && <p role="status" className="text-sm text-dark-grey">{message}</p>}
      <Table head={['Domain', 'Owner', 'Trust Score', 'Assets', 'Alerts', 'Dimension Weights']} empty="No domains are defined.">
        {(data ?? []).map(d => (
          <tr key={d.id} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal">{d.name}</td>
            <td className="px-4 py-3 text-dark-grey">{d.owner}</td>
            <td className="px-4 py-3">{d.score === null ? '—' : <TrustScoreBadge score={d.score} size="sm" />}</td>
            <td className="px-4 py-3 font-mono">{d.assets}</td>
            <td className="px-4 py-3 font-mono">{d.alerts}</td>
            <td className="px-4 py-3">
              <div className="flex gap-1 flex-wrap">
                {Object.entries(d.weights).map(([k, v]) => (
                  <span key={k} className="text-[10px] bg-light-grey px-1 py-0.5 rounded" title={`${k} weight`}>{k.slice(0, 4)} {Math.round(v * 100)}%</span>
                ))}
              </div>
            </td>
          </tr>
        ))}
      </Table>
    </Page>
  )
}
