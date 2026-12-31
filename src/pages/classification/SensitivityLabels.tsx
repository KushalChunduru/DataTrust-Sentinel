import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import Page, { Card } from '../../components/Page'
import SensitivityBadge from '../../components/SensitivityBadge'

const GUIDANCE: Record<string, { description: string; handling: string }> = {
  Public: { description: 'No restrictions', handling: 'Open access' },
  Internal: { description: 'Organization-internal data', handling: 'Authenticated access; no external sharing' },
  Confidential: { description: 'Personal or business-sensitive data', handling: 'Need-to-know access; masked in the UI; audit logged' },
  Restricted: { description: 'Health, payment card, credential and government identifier data', handling: 'Strict access control; always masked; encrypted at rest' },
}

interface Label {
  name: string
  columns: number
  regulation: string | null
}

const sample: Label[] = [
  { name: 'Public', columns: 12, regulation: null },
  { name: 'Internal', columns: 85, regulation: 'GDPR' },
  { name: 'Confidential', columns: 34, regulation: 'GDPR,DPDP Act 2023' },
  { name: 'Restricted', columns: 18, regulation: 'PCI DSS,HIPAA' },
]

async function load(): Promise<Label[]> {
  const order = Object.keys(GUIDANCE)
  return (await api.getClassificationLabels())
    .map(l => ({ name: l.name, columns: l.column_count, regulation: l.regulation }))
    .sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name))
}

export default function SensitivityLabels() {
  const { data, live, loading, error } = useLive(load, sample)
  return (
    <Page title="Sensitivity Labels" live={live} loading={loading} error={error}>
      {data?.length === 0 && <p className="text-sm text-medium-grey">No sensitivity labels are defined.</p>}
      <div className="grid grid-cols-2 gap-4">
        {(data ?? []).map(l => (
          <Card key={l.name} className="p-5">
            <div className="flex items-center justify-between mb-3">
              <SensitivityBadge label={l.name} />
              <span className="text-2xl font-bold text-charcoal">{l.columns}<span className="sr-only"> columns</span></span>
            </div>
            <p className="text-sm text-dark-grey mb-2">{GUIDANCE[l.name]?.description}</p>
            <div className="text-xs bg-light-grey rounded-input p-3 text-dark-grey">
              <p><span className="font-medium text-charcoal">Handling: </span>{GUIDANCE[l.name]?.handling ?? '—'}</p>
              {l.regulation && <p className="mt-1"><span className="font-medium text-charcoal">Regulations: </span>{l.regulation.split(',').join(', ')}</p>}
            </div>
          </Card>
        ))}
      </div>
    </Page>
  )
}
