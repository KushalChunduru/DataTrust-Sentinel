import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import type { ContractCompliance } from '../../api/types'
import Page, { Card, Table } from '../../components/Page'

interface Slo {
  id: string
  contract: string
  checks: { name: string; actual: string; target: string; met: boolean }[]
  compliance30d: number | null
  met: boolean
}

interface Dashboard {
  slos: Slo[]
  /** Incident counts by severity, then status. */
  incidents: Record<string, Record<string, number>>
}

const sample: Dashboard = {
  slos: [
    { id: 's1', contract: 'orders', checks: [{ name: 'Trust score', actual: '92', target: '85', met: true }], compliance30d: 98.5, met: true },
    { id: 's2', contract: 'transactions', checks: [{ name: 'Trust score', actual: '61', target: '85', met: false }], compliance30d: 72, met: false },
  ],
  incidents: { critical: { open: 1 }, high: { investigating: 1 } },
}

const round = (value: number | null) => (value === null ? '—' : String(Math.round(value * 10) / 10))

function toSlo(c: ContractCompliance): Slo {
  return {
    id: c.contract_id,
    contract: c.contract_name,
    met: c.overall_compliant,
    compliance30d: c.compliance_pct_30d,
    checks: [
      c.trust_score_sla === null ? null : { name: 'Trust score', actual: round(c.trust_score_actual), target: `≥ ${c.trust_score_sla}`, met: c.trust_score_ok },
      c.freshness_hours_sla === null ? null : { name: 'Freshness (hours)', actual: round(c.freshness_hours_actual), target: `≤ ${c.freshness_hours_sla}`, met: c.freshness_ok },
      { name: 'Completeness %', actual: round(c.completeness_actual), target: '', met: c.completeness_ok },
      { name: 'Validity %', actual: round(c.validity_actual), target: '', met: c.validity_ok },
    ].filter(check => check !== null),
  }
}

async function load(): Promise<Dashboard> {
  const [contracts, summary] = await Promise.all([api.getContracts(), api.sloDashboard()])
  const compliance = await Promise.all(contracts.items.map(c => api.getContractCompliance(c.id)))
  return { slos: compliance.map(toSlo), incidents: summary.slo_summary }
}

export default function SLODashboard() {
  const { data, live, loading, error } = useLive(load, sample)
  const slos = data?.slos ?? []
  const scored = slos.filter(s => s.compliance30d !== null)
  const tiles = [
    { label: 'SLOs Met', value: String(slos.filter(s => s.met).length), color: 'text-success' },
    { label: 'SLOs Breached', value: String(slos.filter(s => !s.met).length), color: 'text-error' },
    {
      label: 'Avg Compliance (30 days)', color: 'text-charcoal',
      value: scored.length ? `${round(scored.reduce((sum, s) => sum + (s.compliance30d ?? 0), 0) / scored.length)}%` : '—',
    },
  ]

  return (
    <Page title="SLO Dashboard" live={live} loading={loading} error={error}>
      <div className="grid grid-cols-3 gap-4">
        {tiles.map(t => (
          <Card key={t.label} className="p-4 text-center">
            <p className={`text-3xl font-bold ${t.color}`}>{t.value}</p>
            <p className="text-sm text-dark-grey">{t.label}</p>
          </Card>
        ))}
      </div>
      <Table head={['Data contract', 'Checks', '30-day compliance', 'Status']} empty="No data contracts are defined, so there are no SLOs to measure.">
        {slos.map(s => (
          <tr key={s.id} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal">{s.contract}</td>
            <td className="px-4 py-3 text-xs">
              {s.checks.map(c => (
                <p key={c.name} className={c.met ? 'text-dark-grey' : 'text-error font-medium'}>
                  {c.name}: {c.actual} {c.target && `(target ${c.target})`}
                </p>
              ))}
            </td>
            <td className="px-4 py-3 font-mono">{s.compliance30d === null ? '—' : `${round(s.compliance30d)}%`}</td>
            <td className="px-4 py-3">
              <span className={`text-xs px-2 py-0.5 rounded ${s.met ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>{s.met ? 'Met' : 'Breached'}</span>
            </td>
          </tr>
        ))}
      </Table>
      <h2 className="text-lg font-semibold text-charcoal">Incidents by severity</h2>
      <Table head={['Severity', 'Open', 'Investigating', 'Resolved']} empty="No incidents recorded.">
        {Object.entries(data?.incidents ?? {}).map(([severity, counts]) => (
          <tr key={severity} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal capitalize">{severity}</td>
            {['open', 'investigating', 'resolved'].map(status => <td key={status} className="px-4 py-3 font-mono">{counts[status] ?? 0}</td>)}
          </tr>
        ))}
      </Table>
    </Page>
  )
}
