import { useState } from 'react'
import { Download, Search } from 'lucide-react'
import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { downloadCsv } from '../../api/download'
import { auditLog } from '../../data/mockData'
import Page, { Table } from '../../components/Page'

interface Entry {
  id: string
  timestamp: string
  user: string
  action: string
  resource: string
  details: string
  ip: string
}

const sample: Entry[] = auditLog.map(e => ({
  id: e.id, timestamp: e.timestamp, user: e.userName, action: e.action,
  resource: e.resourceType, details: e.details, ip: e.ipAddress,
}))

async function load(): Promise<Entry[]> {
  const [events, users] = await Promise.all([
    api.getAuditLog({ limit: 100 }),
    // Only administrators may list users; others see the identifier.
    api.getUsers().catch(() => []),
  ])
  const names = new Map(users.map(u => [u.id, u.display_name]))
  return events.items.map(e => ({
    id: e.id, timestamp: e.timestamp, user: names.get(e.actor_id) ?? e.actor_id.slice(-8),
    action: e.action, resource: e.resource_type,
    details: e.response_status ? `Status ${e.response_status}` : '', ip: e.ip_address ?? '—',
  }))
}

export default function AuditLog() {
  const { data, live, loading, error } = useLive(load, sample)
  const [search, setSearch] = useState('')
  const needle = search.toLowerCase()
  const rows = (data ?? []).filter(e => `${e.user} ${e.action} ${e.resource} ${e.details}`.toLowerCase().includes(needle))

  function exportCsv() {
    downloadCsv('audit-log.csv', [
      ['Timestamp', 'User', 'Action', 'Resource', 'Details', 'IP address'],
      ...rows.map(e => [e.timestamp, e.user, e.action, e.resource, e.details, e.ip]),
    ])
  }

  return (
    <Page
      title={`Audit Log (${rows.length})`} live={live} loading={loading} error={error}
      actions={
        <button onClick={exportCsv} disabled={rows.length === 0}
          className="flex items-center gap-2 px-4 py-2 bg-light-grey text-charcoal text-sm font-medium rounded-input hover:bg-gray-200">
          <Download size={16} aria-hidden="true" /> Export CSV
        </button>
      }
    >
      <div className="relative max-w-md">
        <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-medium-grey" aria-hidden="true" />
        <input type="search" aria-label="Search audit log" placeholder="Search audit log..." value={search}
          onChange={e => setSearch(e.target.value)}
          className="w-full pl-9 pr-4 py-2 text-sm border border-gray-200 rounded-input bg-white focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20" />
      </div>
      {live && <p className="text-xs text-medium-grey">Showing the latest 100 entries.</p>}
      <Table head={['Timestamp', 'User', 'Action', 'Resource', 'Details', 'IP Address']} empty="No matching entries.">
        {rows.map(e => (
          <tr key={e.id} className="border-b border-gray-50">
            <td className="px-4 py-2 text-xs text-medium-grey font-mono">{new Date(e.timestamp).toLocaleString()}</td>
            <td className="px-4 py-2 font-medium text-charcoal">{e.user}</td>
            <td className="px-4 py-2 text-dark-grey break-all">{e.action}</td>
            <td className="px-4 py-2 text-dark-grey">{e.resource}</td>
            <td className="px-4 py-2 text-xs text-dark-grey">{e.details}</td>
            <td className="px-4 py-2 font-mono text-xs text-medium-grey">{e.ip}</td>
          </tr>
        ))}
      </Table>
    </Page>
  )
}
