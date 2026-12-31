import { useState } from 'react'
import { Sparkles, Check, X } from 'lucide-react'
import { api } from '../../api/client'
import { errorText, useLive } from '../../api/useLive'
import { qualityRules } from '../../data/mockData'
import Page, { Card } from '../../components/Page'
import StatusBadge from '../../components/StatusBadge'

interface Suggestion {
  id: string
  name: string
  severity: string
  target: string
  definition: string
  enabled: boolean
}

const sample: Suggestion[] = qualityRules.filter(r => r.type === 'ai-suggested').map(r => ({
  id: r.id, name: r.name, severity: r.severity, definition: r.definition, enabled: false,
  target: `${r.assetName}${r.columnName ? `.${r.columnName}` : ''}`,
}))

async function load(): Promise<Suggestion[]> {
  const [rules, assets] = await Promise.all([api.listRules({ limit: 100 }), api.listAssets({ limit: 100 })])
  const names = new Map<string, string>(assets.items.map(a => [a.id, a.name]))
  return rules.items.filter(r => r.is_auto_generated).map(r => ({
    id: r.id, name: r.name, severity: r.severity, enabled: r.enabled, definition: `${r.rule_type} ${JSON.stringify(r.parameters)}`,
    target: names.get(r.asset_id) ?? '—',
  }))
}

export default function AISuggestions() {
  const { data, live, loading, error, reload } = useLive(load, sample)
  const [message, setMessage] = useState('')

  async function decide(rule: Suggestion, accept: boolean) {
    if (!accept && !window.confirm(`Delete the suggested rule "${rule.name}"?`)) return
    try {
      if (accept) await api.updateRule(rule.id, { enabled: true })
      else await api.deleteRule(rule.id)
      setMessage(accept ? `Successfully enabled ${rule.name}.` : `Successfully deleted ${rule.name}.`)
      reload()
    } catch (e) {
      setMessage(errorText(e))
    }
  }

  return (
    <Page
      title={<span className="flex items-center gap-2"><Sparkles size={20} className="text-fujitsu-red" aria-hidden="true" /> AI-Suggested Rules</span>}
      live={live} loading={loading} error={error}
    >
      <p className="text-sm text-dark-grey">Rules generated automatically from profiling results.</p>
      {message && <p role="status" className="text-sm text-dark-grey">{message}</p>}
      {data?.length === 0 && <p className="text-sm text-medium-grey">No automatically generated rules.</p>}
      {(data ?? []).map(r => (
        <Card key={r.id} className="p-4">
          <div className="flex items-start justify-between gap-4">
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-1">
                <h2 className="font-medium text-charcoal">{r.name}</h2>
                <StatusBadge status={r.severity} variant="pill" />
                {r.enabled && <span className="text-xs text-success">Enabled</span>}
              </div>
              <p className="text-sm text-dark-grey mb-2">{r.target}</p>
              <code className="text-xs bg-light-grey px-2 py-1 rounded font-mono text-dark-grey block">{r.definition}</code>
            </div>
            {live && (
              <div className="flex gap-2">
                {!r.enabled && (
                  <button onClick={() => void decide(r, true)} aria-label={`Accept ${r.name}`} className="p-2 bg-success/10 text-success rounded-input hover:bg-success/20"><Check size={16} /></button>
                )}
                <button onClick={() => void decide(r, false)} aria-label={`Reject ${r.name}`} className="p-2 bg-error/10 text-error rounded-input hover:bg-error/20"><X size={16} /></button>
              </div>
            )}
          </div>
        </Card>
      ))}
    </Page>
  )
}
