import { useState } from 'react'
import { Download } from 'lucide-react'
import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { downloadText } from '../../api/download'
import { qualityRules } from '../../data/mockData'
import Page, { Card } from '../../components/Page'

interface Export {
  assets: { id: string; name: string }[]
  selected: string
  suite: Record<string, unknown> | null
}

const sample: Export = {
  assets: [], selected: '',
  suite: {
    expectation_suite_name: 'datatrust_sentinel_sample',
    expectations: qualityRules.filter(r => r.isActive && r.type !== 'custom').map(r => ({
      expectation_type: r.definition.split('(')[0], kwargs: { column: r.columnName },
    })),
  },
}

async function load(choice: string): Promise<Export> {
  const [assets, rules] = await Promise.all([api.listAssets({ limit: 100 }), api.listRules({ limit: 100 })])
  const withRules = new Set(rules.items.map(r => r.asset_id))
  const options = assets.items.filter(a => withRules.has(a.id)).map(a => ({ id: a.id as string, name: a.name as string }))
  const selected = choice || (options[0]?.id ?? '')
  return { assets: options, selected, suite: selected ? await api.exportRulesAsGX(selected) : null }
}

export default function GXExport() {
  const [choice, setChoice] = useState('')
  const { data, live, loading, error } = useLive(() => load(choice), sample, choice)
  const json = data?.suite ? JSON.stringify(data.suite, null, 2) : ''

  return (
    <Page
      title="Great Expectations Export" live={live} loading={loading} error={error}
      actions={
        <>
          {live && (
            <select aria-label="Asset" value={data?.selected ?? ''} onChange={e => setChoice(e.target.value)}
              className="text-sm border border-gray-200 rounded-input px-2 py-2 bg-white">
              {data?.assets.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          )}
          <button onClick={() => downloadText('expectation_suite.json', json, 'application/json')} disabled={!json}
            className="flex items-center gap-2 px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover disabled:opacity-50">
            <Download size={16} aria-hidden="true" /> Export Suite
          </button>
        </>
      }
    >
      {json ? (
        <Card className="p-4">
          <pre className="text-xs font-mono text-dark-grey overflow-auto max-h-96 bg-light-grey p-4 rounded-input">{json}</pre>
        </Card>
      ) : (
        <p className="text-sm text-medium-grey">No rules are defined yet.</p>
      )}
    </Page>
  )
}
