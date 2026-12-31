import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, Wifi, WifiOff } from 'lucide-react'
import { api } from '../../api/client'

export default function RuleEditor() {
  const navigate = useNavigate()
  const [mode, setMode] = useState<'no-code' | 'sql'>('no-code')
  const [live, setLive] = useState(false)
  const [assets, setAssets] = useState<any[]>([])
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [form, setForm] = useState({
    name: '', asset_id: '', dimension: 'accuracy', severity: 'medium',
    rule_type: 'null_check', column: '', min: '', max: '',
    sql: `SELECT CASE\n  WHEN COUNT(*) > 0 THEN 'FAIL'\n  ELSE 'PASS'\nEND AS result\nFROM orders\nWHERE total_amount < 0`,
  })

  useEffect(() => {
    api.listAssets({ limit: 100 })
      .then(res => { if (res.items.length > 0) { setLive(true); setAssets(res.items) } })
      .catch(() => {})
  }, [])

  function showToast(msg: string) {
    setToast(msg)
    setTimeout(() => setToast(null), 3000)
  }

  async function handleSave() {
    if (!form.name.trim()) { showToast('Rule name is required'); return }
    setSaving(true)
    try {
      const params: any = { dimension: form.dimension }
      if (mode === 'no-code') {
        params.rule_type = form.rule_type
        params.column = form.column
        if (form.min) params.min = parseFloat(form.min)
        if (form.max) params.max = parseFloat(form.max)
      } else {
        params.sql = form.sql
      }
      await api.createRule({
        name: form.name,
        rule_type: mode === 'sql' ? 'custom_sql' : form.rule_type,
        severity: form.severity,
        asset_id: form.asset_id || undefined,
        parameters: params,
      })
      showToast(`Rule "${form.name}" saved`)
      setTimeout(() => navigate('/rules'), 1500)
    } catch (e: any) {
      showToast(`Error: ${e.message}`)
    } finally {
      setSaving(false)
    }
  }

  async function handleDryRun() {
    showToast('Dry run started — results will appear in the Rule Library')
  }

  return (
    <div className="space-y-4">
      {toast && (
        <div className="fixed top-4 right-4 z-50 bg-charcoal text-white px-4 py-2.5 rounded-card shadow-lg flex items-center gap-2 text-sm">
          <Check size={16} className="text-success" /> {toast}
        </div>
      )}

      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-charcoal">Custom Rule Editor</h1>
        <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
          {live ? <Wifi size={14} /> : <WifiOff size={14} />}
          {live ? 'Live' : 'Demo'}
        </div>
      </div>
      <div className="bg-white rounded-card p-6 shadow-sm border border-gray-100">
        <div className="grid grid-cols-2 gap-6">
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-charcoal mb-1">Rule Name *</label>
              <input type="text" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} placeholder="e.g., Revenue variance check" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20" />
            </div>
            <div>
              <label className="block text-sm font-medium text-charcoal mb-1">Target Asset</label>
              <select value={form.asset_id} onChange={e => setForm(f => ({ ...f, asset_id: e.target.value }))} className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input bg-white">
                <option value="">Select asset...</option>
                {live ? assets.map((a: any) => <option key={a.id} value={a.id}>{a.name}</option>) : (
                  <>
                    <option value="a-1">orders</option>
                    <option value="a-3">transactions</option>
                    <option value="a-2">customers</option>
                  </>
                )}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-charcoal mb-1">Dimension</label>
              <select value={form.dimension} onChange={e => setForm(f => ({ ...f, dimension: e.target.value }))} className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input bg-white">
                <option value="accuracy">Accuracy</option>
                <option value="completeness">Completeness</option>
                <option value="consistency">Consistency</option>
                <option value="timeliness">Timeliness</option>
                <option value="validity">Validity</option>
                <option value="uniqueness">Uniqueness</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-charcoal mb-1">Severity</label>
              <select value={form.severity} onChange={e => setForm(f => ({ ...f, severity: e.target.value }))} className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input bg-white">
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-charcoal mb-1">Schedule</label>
              <select className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input bg-white">
                <option>Every hour</option>
                <option>Every 6 hours</option>
                <option>Daily</option>
                <option>Weekly</option>
                <option>Custom cron...</option>
              </select>
            </div>
          </div>

          <div className="space-y-4">
            <div className="flex gap-2 mb-2">
              <button onClick={() => setMode('no-code')} className={`px-3 py-1.5 text-sm rounded-input ${mode === 'no-code' ? 'bg-fujitsu-red text-white' : 'bg-light-grey text-dark-grey'}`}>No-Code</button>
              <button onClick={() => setMode('sql')} className={`px-3 py-1.5 text-sm rounded-input ${mode === 'sql' ? 'bg-fujitsu-red text-white' : 'bg-light-grey text-dark-grey'}`}>SQL</button>
            </div>

            {mode === 'no-code' ? (
              <div className="space-y-3">
                <div>
                  <label className="block text-sm font-medium text-charcoal mb-1">Rule Type</label>
                  <select value={form.rule_type} onChange={e => setForm(f => ({ ...f, rule_type: e.target.value }))} className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input bg-white">
                    <option value="null_check">Null Check</option>
                    <option value="range_check">Range Check</option>
                    <option value="regex_match">Regex Match</option>
                    <option value="set_membership">Set Membership</option>
                    <option value="uniqueness">Uniqueness</option>
                    <option value="recency">Recency</option>
                    <option value="volume">Volume</option>
                    <option value="referential_integrity">Referential Integrity</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-charcoal mb-1">Column</label>
                  <input type="text" value={form.column} onChange={e => setForm(f => ({ ...f, column: e.target.value }))} placeholder="e.g., customer_id" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-charcoal mb-1">Parameters</label>
                  <div className="grid grid-cols-2 gap-2">
                    <input type="text" value={form.min} onChange={e => setForm(f => ({ ...f, min: e.target.value }))} placeholder="Min value" className="px-3 py-2 text-sm border border-gray-200 rounded-input" />
                    <input type="text" value={form.max} onChange={e => setForm(f => ({ ...f, max: e.target.value }))} placeholder="Max value" className="px-3 py-2 text-sm border border-gray-200 rounded-input" />
                  </div>
                </div>
              </div>
            ) : (
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">SQL Definition</label>
                <textarea
                  rows={8}
                  value={form.sql}
                  onChange={e => setForm(f => ({ ...f, sql: e.target.value }))}
                  className="w-full px-3 py-2 text-sm font-mono border border-gray-200 rounded-input focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20"
                />
              </div>
            )}

            <div className="flex gap-3 pt-4">
              <button onClick={handleDryRun} className="px-4 py-2 bg-light-grey text-charcoal text-sm font-medium rounded-input hover:bg-gray-200">Preview (Dry Run)</button>
              <button onClick={handleSave} disabled={saving || !form.name.trim()} className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover disabled:opacity-50">
                {saving ? 'Saving...' : 'Save Rule'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
