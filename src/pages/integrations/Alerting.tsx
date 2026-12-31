import { useState, useEffect } from 'react'
import { Bell, Mail, MessageSquare, AlertTriangle, Webhook, Plus, X, Check, Trash2, Wifi, WifiOff } from 'lucide-react'
import { api } from '../../api/client'
import StatusBadge from '../../components/StatusBadge'

const mockChannels = [
  { id: 'ch-1', name: '#data-quality-alerts', type: 'Slack', icon: MessageSquare, status: 'Connected', lastAlert: '25 minutes ago', alertCount: 142 },
  { id: 'ch-2', name: 'data-team@company.com', type: 'Email', icon: Mail, status: 'Connected', lastAlert: '2 hours ago', alertCount: 89 },
  { id: 'ch-3', name: '#critical-incidents', type: 'Slack', icon: MessageSquare, status: 'Connected', lastAlert: '25 minutes ago', alertCount: 23 },
  { id: 'ch-4', name: 'PagerDuty Service', type: 'PagerDuty', icon: AlertTriangle, status: 'Connected', lastAlert: '3 days ago', alertCount: 5 },
  { id: 'ch-5', name: 'Webhook: pipeline-monitor', type: 'Webhook', icon: Webhook, status: 'Connected', lastAlert: '1 hour ago', alertCount: 67 },
  { id: 'ch-6', name: 'Teams: Data Ops', type: 'Teams', icon: Bell, status: 'Disconnected', lastAlert: 'Never', alertCount: 0 },
]

const typeIcons: Record<string, any> = { slack: MessageSquare, email: Mail, webhook: Webhook, pagerduty: AlertTriangle, teams: Bell }

export default function Alerting() {
  const [live, setLive] = useState(false)
  const [channels, setChannels] = useState<any[]>([])
  const [showAdd, setShowAdd] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [form, setForm] = useState({ name: '', channel_type: 'slack', destination: '' })

  async function load() {
    try {
      const res = await api.listAlertChannels(100)
      if (res.items.length > 0) {
        setLive(true)
        setChannels(res.items)
      }
    } catch { /* fallback */ }
  }

  useEffect(() => { load() }, [])

  function showToastMsg(msg: string) {
    setToast(msg)
    setTimeout(() => setToast(null), 3000)
  }

  async function handleAdd() {
    if (!form.name.trim()) return
    try {
      await api.createAlertChannel({
        name: form.name,
        channel_type: form.channel_type,
        config: { destination: form.destination || form.name },
      })
      setShowAdd(false)
      setForm({ name: '', channel_type: 'slack', destination: '' })
      showToastMsg(`Channel "${form.name}" created`)
      await load()
    } catch (e: any) {
      showToastMsg(`Error: ${e.message}`)
    }
  }

  async function handleDelete(id: string, name: string) {
    try {
      await api.deleteAlertChannel(id)
      showToastMsg(`Channel "${name}" removed`)
      await load()
    } catch (e: any) {
      showToastMsg(`Error: ${e.message}`)
    }
  }

  const displayChannels = live && channels.length > 0 ? channels.map((ch: any) => ({
    id: ch.id,
    name: ch.name,
    type: ch.channel_type ?? ch.type ?? 'webhook',
    status: ch.is_active ? 'Connected' : 'Disconnected',
    lastAlert: ch.last_alert_at ? new Date(ch.last_alert_at).toLocaleString() : 'Never',
    alertCount: ch.alert_count ?? 0,
  })) : mockChannels

  return (
    <div className="space-y-4">
      {toast && (
        <div className="fixed top-4 right-4 z-50 bg-charcoal text-white px-4 py-2.5 rounded-card shadow-lg flex items-center gap-2 text-sm">
          <Check size={16} className="text-success" /> {toast}
        </div>
      )}

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold text-charcoal">Alert Channels</h1>
          <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
            {live ? <Wifi size={14} /> : <WifiOff size={14} />}
            {live ? 'Live' : 'Demo'}
          </div>
        </div>
        <button onClick={() => setShowAdd(true)} className="flex items-center gap-2 px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover">
          <Plus size={16} /> Add Channel
        </button>
      </div>

      {showAdd && (
        <div className="fixed inset-0 bg-black/40 z-40 flex items-center justify-center" onClick={() => setShowAdd(false)}>
          <div className="bg-white rounded-card p-6 shadow-xl w-[440px] space-y-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-charcoal">Add Alert Channel</h2>
              <button onClick={() => setShowAdd(false)} className="text-medium-grey hover:text-charcoal"><X size={20} /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">Channel Name *</label>
                <input type="text" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} placeholder="e.g., #data-alerts" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20" />
              </div>
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">Type</label>
                <select value={form.channel_type} onChange={e => setForm(f => ({ ...f, channel_type: e.target.value }))} className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input bg-white">
                  <option value="slack">Slack</option>
                  <option value="email">Email</option>
                  <option value="webhook">Webhook</option>
                  <option value="pagerduty">PagerDuty</option>
                  <option value="teams">Teams</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">Destination</label>
                <input type="text" value={form.destination} onChange={e => setForm(f => ({ ...f, destination: e.target.value }))} placeholder="URL or address" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input" />
              </div>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button onClick={() => setShowAdd(false)} className="px-4 py-2 text-sm text-dark-grey bg-light-grey rounded-input hover:bg-gray-200">Cancel</button>
              <button onClick={handleAdd} disabled={!form.name.trim()} className="px-4 py-2 text-sm text-white bg-fujitsu-red rounded-input hover:bg-fujitsu-red-hover disabled:opacity-50">Create Channel</button>
            </div>
          </div>
        </div>
      )}

      <div className="bg-white rounded-card shadow-sm border border-gray-100 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-light-grey border-b border-gray-200">
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Channel</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Type</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Status</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Last Alert</th>
              <th className="text-right px-4 py-3 font-medium text-dark-grey">Total Alerts</th>
              {live && <th className="text-right px-4 py-3 font-medium text-dark-grey">Actions</th>}
            </tr>
          </thead>
          <tbody>
            {displayChannels.map((ch: any) => {
              const Icon = typeIcons[(ch.type ?? '').toLowerCase()] ?? Bell
              return (
                <tr key={ch.id} className="border-b border-gray-50 hover:bg-light-grey/50">
                  <td className="px-4 py-3 flex items-center gap-2">
                    <Icon size={16} className="text-dark-grey" />
                    <span className="font-medium text-charcoal">{ch.name}</span>
                  </td>
                  <td className="px-4 py-3 text-dark-grey capitalize">{ch.type}</td>
                  <td className="px-4 py-3"><StatusBadge status={ch.status} /></td>
                  <td className="px-4 py-3 text-medium-grey">{ch.lastAlert}</td>
                  <td className="px-4 py-3 text-right font-mono">{ch.alertCount}</td>
                  {live && (
                    <td className="px-4 py-3 text-right">
                      <button onClick={() => handleDelete(ch.id, ch.name)} className="text-error hover:text-red-700"><Trash2 size={14} /></button>
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
