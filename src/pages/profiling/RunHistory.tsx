import { useState } from 'react'
import { api } from '../../api/client'
import { errorText, useLive } from '../../api/useLive'
import { assets } from '../../data/mockData'
import Page, { Table } from '../../components/Page'
import StatusBadge from '../../components/StatusBadge'

interface Run {
  id: string
  asset: string
  started: string
  seconds: number | null
  status: string
  error: string
}

interface History {
  runs: Run[]
  assets: { id: string; name: string }[]
}

const sample: History = {
  runs: assets.slice(0, 15).map((a, i) => ({
    id: `run-${i}`, asset: a.fullName, started: new Date(2026, 11, 16, 8 - Math.floor(i / 3)).toISOString(),
    seconds: 20 + i * 7, status: i === 7 ? 'failed' : 'completed', error: '',
  })),
  assets: [],
}

async function load(): Promise<History> {
  const [runs, found] = await Promise.all([api.listProfilingRuns(), api.listAssets({ limit: 100 })])
  const names = new Map<string, string>(found.items.map(a => [a.id, a.name]))
  return {
    runs: runs.map(r => ({
      id: r.id,
      asset: names.get(String(r.result?.asset_id)) ?? String(r.result?.asset_id ?? '—').slice(-8),
      started: r.started_at ?? r.created_at,
      seconds: r.started_at && r.completed_at ? Math.round((Date.parse(r.completed_at) - Date.parse(r.started_at)) / 1000) : null,
      status: r.status,
      error: r.error_message ?? '',
    })),
    assets: found.items.map(a => ({ id: a.id, name: a.name })),
  }
}

export default function RunHistory() {
  const { data, live, loading, error, reload } = useLive(load, sample)
  const [assetId, setAssetId] = useState('')
  const [message, setMessage] = useState('')

  async function run() {
    try {
      await api.triggerProfiling(assetId)
      setMessage('Profiling run started.')
      setTimeout(reload, 2000)
    } catch (e) {
      setMessage(errorText(e))
    }
  }

  return (
    <Page
      title="Profiling Run History" live={live} loading={loading} error={error}
      actions={live && (
        <>
          <select aria-label="Asset to profile" value={assetId} onChange={e => setAssetId(e.target.value)}
            className="text-sm border border-gray-200 rounded-input px-2 py-2 bg-white">
            <option value="">Select asset</option>
            {data?.assets.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
          <button onClick={() => void run()} disabled={!assetId}
            className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover disabled:opacity-50">
            Run Profiling
          </button>
        </>
      )}
    >
      {message && <p role="status" className="text-sm text-dark-grey">{message}</p>}
      <Table head={['Asset', 'Started', 'Duration', 'Status']} empty="No profiling runs yet.">
        {(data?.runs ?? []).map(r => (
          <tr key={r.id} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal">{r.asset}</td>
            <td className="px-4 py-3 text-dark-grey">{new Date(r.started).toLocaleString()}</td>
            <td className="px-4 py-3 font-mono text-dark-grey">{r.seconds === null ? '—' : `${r.seconds}s`}</td>
            <td className="px-4 py-3" title={r.error}><StatusBadge status={r.status} /></td>
          </tr>
        ))}
      </Table>
    </Page>
  )
}
