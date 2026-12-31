import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Wifi, WifiOff, Plus, Database, RefreshCw, X, Check, Trash2, Upload } from 'lucide-react'
import { api } from '../../api/client'
import { dataSources as mockSources } from '../../data/mockData'
import StatusBadge from '../../components/StatusBadge'

const connectorIcons: Record<string, string> = {
  PostgreSQL: '🐘', 'Fujitsu Enterprise Postgres': '🏢', Snowflake: '❄️', BigQuery: '📊',
  S3: '📦', MongoDB: '🍃', Kafka: '📡', Oracle: '🔶', MySQL: '🐬', Databricks: '⚡',
  postgresql: '🐘', snowflake: '❄️', bigquery: '📊', s3: '📦', mongodb: '🍃',
  kafka: '📡', mysql: '🐬', sqlite: '📁', mssql: '🗄️', csv: '📄',
}

const sourceTypes = ['postgresql', 'mysql', 'snowflake', 'bigquery', 'mongodb', 's3', 'sqlite', 'mssql', 'csv', 'kafka']

export default function Connectors() {
  const navigate = useNavigate()
  const [live, setLive] = useState(false)
  const [sources, setSources] = useState<any[]>([])
  const [showAdd, setShowAdd] = useState(false)
  const [syncing, setSyncing] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [form, setForm] = useState({ name: '', source_type: 'postgresql', description: '', host: '', port: '5432', database: '' })

  async function load() {
    try {
      const res = await api.listSources(100)
      if (res.items.length > 0) {
        setLive(true)
        setSources(res.items)
      }
    } catch { /* fallback */ }
  }

  useEffect(() => { load() }, [])

  const dataSources = live && sources.length > 0 ? sources.map((s: any) => ({
    id: s.id,
    name: s.name,
    type: s.source_type ?? s.type ?? 'unknown',
    status: s.status ?? 'active',
    host: s.connection_params?.host ?? '—',
    assetCount: s.asset_count ?? 0,
    environment: s.environment ?? 'production',
    lastSync: s.last_sync_at ?? s.updated_at ?? s.created_at,
    description: s.description ?? '',
  })) : mockSources

  function showToast(msg: string) {
    setToast(msg)
    setTimeout(() => setToast(null), 3000)
  }

  async function handleAdd() {
    if (!form.name.trim()) return
    try {
      await api.createSource({
        name: form.name,
        source_type: form.source_type,
        description: form.description || undefined,
        connection_params: { host: form.host || 'localhost', port: parseInt(form.port) || 5432, database: form.database || form.name },
      })
      setShowAdd(false)
      setForm({ name: '', source_type: 'postgresql', description: '', host: '', port: '5432', database: '' })
      showToast(`Connector "${form.name}" created`)
      await load()
    } catch (e: any) {
      showToast(`Error: ${e.message}`)
    }
  }

  async function handleSync(id: string) {
    setSyncing(id)
    showToast('Sync triggered — profiling will run on schedule')
    setTimeout(() => setSyncing(null), 2000)
  }

  async function handleDelete(id: string, name: string) {
    try {
      await api.deleteSource(id)
      showToast(`Connector "${name}" removed`)
      await load()
    } catch (e: any) {
      showToast(`Error: ${e.message}`)
    }
  }

  return (
    <div className="space-y-4">
      {toast && (
        <div className="fixed top-4 right-4 z-50 bg-charcoal text-white px-4 py-2.5 rounded-card shadow-lg flex items-center gap-2 text-sm animate-in">
          <Check size={16} className="text-success" /> {toast}
        </div>
      )}

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold text-charcoal">Connectors ({dataSources.length})</h1>
          <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
            {live ? <Wifi size={14} /> : <WifiOff size={14} />}
            {live ? 'Live' : 'Demo'}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => navigate('/integrations/upload')} className="flex items-center gap-2 px-4 py-2 bg-charcoal text-white text-sm font-medium rounded-input hover:bg-charcoal/90">
            <Upload size={16} /> Upload CSV
          </button>
          <button onClick={() => setShowAdd(true)} className="flex items-center gap-2 px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover">
            <Plus size={16} /> Add Connector
          </button>
        </div>
      </div>

      {showAdd && (
        <div className="fixed inset-0 bg-black/40 z-40 flex items-center justify-center" onClick={() => setShowAdd(false)}>
          <div className="bg-white rounded-card p-6 shadow-xl w-[480px] space-y-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-charcoal">Add Connector</h2>
              <button onClick={() => setShowAdd(false)} className="text-medium-grey hover:text-charcoal"><X size={20} /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">Name *</label>
                <input type="text" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} placeholder="e.g., production_pg" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20" />
              </div>
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">Type</label>
                <select value={form.source_type} onChange={e => setForm(f => ({ ...f, source_type: e.target.value }))} className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input bg-white">
                  {sourceTypes.map(t => <option key={t} value={t}>{connectorIcons[t] || '🔗'} {t}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">Description</label>
                <input type="text" value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))} placeholder="Optional description" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-sm font-medium text-charcoal mb-1">Host</label>
                  <input type="text" value={form.host} onChange={e => setForm(f => ({ ...f, host: e.target.value }))} placeholder="localhost" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-charcoal mb-1">Port</label>
                  <input type="text" value={form.port} onChange={e => setForm(f => ({ ...f, port: e.target.value }))} placeholder="5432" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input" />
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-charcoal mb-1">Database</label>
                <input type="text" value={form.database} onChange={e => setForm(f => ({ ...f, database: e.target.value }))} placeholder="mydb" className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input" />
              </div>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button onClick={() => setShowAdd(false)} className="px-4 py-2 text-sm text-dark-grey bg-light-grey rounded-input hover:bg-gray-200">Cancel</button>
              <button onClick={handleAdd} disabled={!form.name.trim()} className="px-4 py-2 text-sm text-white bg-fujitsu-red rounded-input hover:bg-fujitsu-red-hover disabled:opacity-50">Create Connector</button>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 xl:grid-cols-3 gap-4">
        {dataSources.map((ds: any) => (
          <div key={ds.id} className="bg-white rounded-card p-4 shadow-sm border border-gray-100 hover:shadow-md transition-shadow">
            <div className="flex items-start justify-between mb-3">
              <div className="flex items-center gap-3">
                <span className="text-2xl">{connectorIcons[ds.type] || '🔗'}</span>
                <div>
                  <h3 className="font-medium text-charcoal">{ds.name}</h3>
                  <p className="text-xs text-medium-grey">{ds.type}</p>
                </div>
              </div>
              <StatusBadge status={ds.status} />
            </div>
            <div className="text-sm text-dark-grey space-y-1">
              <p className="font-mono text-xs truncate">{ds.host}</p>
              <div className="flex justify-between">
                <span>{ds.assetCount} assets</span>
                <span>{ds.environment}</span>
              </div>
              <p className="text-xs text-medium-grey">Last sync: {new Date(ds.lastSync).toLocaleString()}</p>
            </div>
            <div className="flex gap-2 mt-3">
              <button onClick={() => handleSync(ds.id)} disabled={syncing === ds.id} className="flex-1 flex items-center justify-center gap-1 px-3 py-1.5 text-xs border border-gray-200 rounded-input hover:bg-light-grey disabled:opacity-50">
                <RefreshCw size={12} className={syncing === ds.id ? 'animate-spin' : ''} /> {syncing === ds.id ? 'Syncing...' : 'Sync'}
              </button>
              <button onClick={() => showToast(`Configure ${ds.name} — coming soon`)} className="flex-1 flex items-center justify-center gap-1 px-3 py-1.5 text-xs border border-gray-200 rounded-input hover:bg-light-grey">
                <Database size={12} /> Configure
              </button>
              {live && (
                <button onClick={() => handleDelete(ds.id, ds.name)} className="flex items-center justify-center px-2 py-1.5 text-xs border border-red-200 text-error rounded-input hover:bg-red-50">
                  <Trash2 size={12} />
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
