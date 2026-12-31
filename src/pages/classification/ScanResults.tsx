import { useState } from 'react'
import { api } from '../../api/client'
import { errorText, useLive } from '../../api/useLive'
import { classificationResults } from '../../data/mockData'
import Page, { Table } from '../../components/Page'
import SensitivityBadge from '../../components/SensitivityBadge'

interface Row {
  id: string
  asset: string
  column: string
  type: string
  confidence: number
  label: string
  regulations: string[]
}

interface Results {
  rows: Row[]
  assets: { id: string; name: string }[]
}

const sample: Results = {
  rows: classificationResults.map(c => ({
    id: c.id, asset: c.assetName, column: c.columnName, type: c.detectedType,
    confidence: c.confidence, label: c.sensitivityLabel, regulations: c.regulations,
  })),
  assets: [],
}

async function load(): Promise<Results> {
  const [scans, compliance, assets] = await Promise.all([
    api.getClassificationScans({ limit: 100 }),
    api.getComplianceReport(),
    api.listAssets({ limit: 100 }),
  ])
  const regulations = new Map(compliance.map(c => [c.column_id, c.regulations]))
  return {
    rows: scans.items.map(c => ({
      id: c.id, asset: c.asset_name ?? '—', column: c.column_name ?? '—', type: c.detected_type ?? '—',
      confidence: c.confidence, label: c.sensitivity_label ?? c.label_name ?? '—',
      regulations: regulations.get(c.column_id) ?? [],
    })),
    assets: assets.items.map(a => ({ id: a.id, name: a.name })),
  }
}

export default function ScanResults() {
  const { data, live, loading, error, reload } = useLive(load, sample)
  const [assetId, setAssetId] = useState('')
  const [message, setMessage] = useState('')

  async function scan() {
    try {
      await api.triggerClassificationScan(assetId)
      setMessage('Classification scan started.')
      setTimeout(reload, 2000)
    } catch (e) {
      setMessage(errorText(e))
    }
  }

  return (
    <Page
      title={`Classification Scan Results (${data?.rows.length ?? 0})`}
      live={live} loading={loading} error={error}
      actions={live && (
        <>
          <select aria-label="Asset to scan" value={assetId} onChange={e => setAssetId(e.target.value)}
            className="text-sm border border-gray-200 rounded-input px-2 py-2 bg-white">
            <option value="">Select asset</option>
            {data?.assets.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
          <button onClick={() => void scan()} disabled={!assetId}
            className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover disabled:opacity-50">
            Run Scan
          </button>
        </>
      )}
    >
      {message && <p role="status" className="text-sm text-dark-grey">{message}</p>}
      <Table head={['Asset', 'Column', 'Detected Type', 'Confidence', 'Label', 'Regulations']} empty="No columns have been classified.">
        {(data?.rows ?? []).map(c => (
          <tr key={c.id} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal">{c.asset}</td>
            <td className="px-4 py-3 text-dark-grey">{c.column}</td>
            <td className="px-4 py-3 text-dark-grey">{c.type}</td>
            <td className="px-4 py-3 font-mono">{(c.confidence * 100).toFixed(0)}%</td>
            <td className="px-4 py-3"><SensitivityBadge label={c.label} /></td>
            <td className="px-4 py-3">
              <div className="flex gap-1 flex-wrap">
                {c.regulations.map(r => <span key={r} className="text-xs bg-purple-50 text-purple-700 px-1.5 py-0.5 rounded">{r}</span>)}
              </div>
            </td>
          </tr>
        ))}
      </Table>
    </Page>
  )
}
