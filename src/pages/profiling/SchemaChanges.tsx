import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import Page, { Table } from '../../components/Page'
import StatusBadge from '../../components/StatusBadge'

interface Change {
  id: string
  asset: string
  type: string
  details: string
  breaking: boolean
  detected: string
}

const sample: Change[] = [
  { id: 'sc-1', asset: 'raw_events', type: 'rename', details: 'cust_id → customer_identifier', breaking: true, detected: '2026-12-16T02:14:00Z' },
  { id: 'sc-2', asset: 'transactions', type: 'addition', details: 'processing_fee (decimal)', breaking: false, detected: '2026-12-15T18:00:00Z' },
  { id: 'sc-3', asset: 'products', type: 'removal', details: 'legacy_sku', breaking: true, detected: '2026-12-13T14:30:00Z' },
]

async function load(): Promise<Change[]> {
  return (await api.listSchemaChanges()).items.map(c => ({
    id: c.id,
    asset: c.asset_name,
    type: c.change_type.replace(/_/g, ' '),
    details: `${c.column_name ?? ''}${c.previous_value || c.current_value ? `: ${c.previous_value ?? '—'} → ${c.current_value ?? '—'}` : ''}`,
    breaking: c.severity === 'breaking',
    detected: c.detected_at,
  }))
}

export default function SchemaChanges() {
  const { data, live, loading, error } = useLive(load, sample)
  return (
    <Page title="Schema Changes" live={live} loading={loading} error={error}>
      <Table head={['Asset', 'Change Type', 'Details', 'Severity', 'Detected']} empty="No schema changes have been detected.">
        {(data ?? []).map(c => (
          <tr key={c.id} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal">{c.asset}</td>
            <td className="px-4 py-3 text-dark-grey capitalize">{c.type}</td>
            <td className="px-4 py-3 font-mono text-xs text-dark-grey">{c.details}</td>
            <td className="px-4 py-3"><StatusBadge status={c.breaking ? 'Critical' : 'Low'} variant="pill" /> <span className="text-xs">{c.breaking ? 'Breaking' : 'Non-breaking'}</span></td>
            <td className="px-4 py-3 text-medium-grey">{new Date(c.detected).toLocaleString()}</td>
          </tr>
        ))}
      </Table>
    </Page>
  )
}
