import { useState } from 'react'
import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { columnProfiles } from '../../data/mockData'
import Page, { Table } from '../../components/Page'
import SensitivityBadge from '../../components/SensitivityBadge'

interface Row {
  id: string
  name: string
  type: string
  nullPct: number | null
  distinct: number | null
  min: string
  max: string
  mean: number | null
  label: string
}

interface Profiles {
  assets: { id: string; name: string }[]
  selected: string
  rows: Row[]
  capturedAt: string | null
}

const text = (value: unknown) => (value === null || value === undefined ? '—' : String(value))

const sample: Profiles = {
  assets: [], selected: '', capturedAt: null,
  rows: columnProfiles.slice(0, 8).map(c => ({
    id: c.id, name: c.name, type: c.dataType, nullPct: c.nullPercent, distinct: c.distinctCount,
    min: text(c.min), max: text(c.max), mean: c.mean, label: c.sensitivityLabel,
  })),
}

/** Without a choice, shows the first asset that has columns. */
async function load(choice: string): Promise<Profiles> {
  const found = (await api.listAssets({ limit: 100 })).items
  const assets = found.map(a => ({ id: a.id as string, name: a.name as string }))
  let selected = choice
  let columns = selected ? await api.getAssetColumns(selected) : []
  // Stops early so that an unprofiled catalogue cannot use up the request limit.
  for (const asset of choice ? [] : assets.slice(0, 10)) {
    columns = await api.getAssetColumns(asset.id)
    selected = asset.id
    if (columns.length > 0) break
  }
  const snapshot = selected ? await api.getLatestProfile(selected).catch(() => null) : null
  const stats = new Map((snapshot?.profile.columns ?? []).map(c => [c.column_name, c]))
  return {
    assets, selected, capturedAt: snapshot?.captured_at ?? null,
    rows: columns.map(c => {
      const s = stats.get(c.name)
      return {
        id: c.id, name: c.name, type: c.data_type, nullPct: s?.null_pct ?? null, distinct: s?.unique_count ?? null,
        min: text(s?.min), max: text(s?.max), mean: s?.mean ?? null, label: c.sensitivity_label ?? 'Internal',
      }
    }),
  }
}

export default function ColumnProfiles() {
  const [choice, setChoice] = useState('')
  const { data, live, loading, error } = useLive(() => load(choice), sample, choice)

  return (
    <Page
      title="Column Profiles" live={live} loading={loading} error={error}
      actions={live && (
        <select aria-label="Asset" value={data?.selected ?? ''} onChange={e => setChoice(e.target.value)}
          className="text-sm border border-gray-200 rounded-input px-2 py-2 bg-white">
          {data?.assets.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      )}
    >
      {live && data && (
        <p className="text-xs text-medium-grey">
          {data.capturedAt ? `Profiled ${new Date(data.capturedAt).toLocaleString()}` : 'This asset has not been profiled, so no statistics are shown.'}
        </p>
      )}
      <Table head={['Column', 'Type', 'Null %', 'Distinct', 'Min', 'Max', 'Mean', 'Sensitivity']} empty="No columns are recorded for this asset.">
        {(data?.rows ?? []).map(c => (
          <tr key={c.id} className="border-b border-gray-50">
            <td className="px-4 py-2 font-medium text-charcoal">{c.name}</td>
            <td className="px-4 py-2 font-mono text-xs text-dark-grey">{c.type}</td>
            <td className="px-4 py-2 font-mono">{c.nullPct ?? '—'}</td>
            <td className="px-4 py-2 font-mono">{c.distinct?.toLocaleString() ?? '—'}</td>
            <td className="px-4 py-2 text-dark-grey">{c.min}</td>
            <td className="px-4 py-2 text-dark-grey">{c.max}</td>
            <td className="px-4 py-2 text-dark-grey">{c.mean?.toLocaleString() ?? '—'}</td>
            <td className="px-4 py-2"><SensitivityBadge label={c.label} /></td>
          </tr>
        ))}
      </Table>
    </Page>
  )
}
