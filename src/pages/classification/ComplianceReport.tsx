import { Download, Printer } from 'lucide-react'
import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { downloadCsv } from '../../api/download'
import type { ComplianceMapping } from '../../api/types'
import { classificationResults } from '../../data/mockData'
import Page, { Card } from '../../components/Page'
import SensitivityBadge from '../../components/SensitivityBadge'

const sample: ComplianceMapping[] = classificationResults.map(c => ({
  column_id: c.id, column_name: c.columnName, asset_name: c.assetName, data_type_detected: c.detectedType,
  sensitivity_category: c.sensitivityLabel, regulations: c.regulations, handling_requirements: {}, confidence: c.confidence,
}))

const button = 'flex items-center gap-2 px-4 py-2 bg-light-grey text-charcoal text-sm font-medium rounded-input hover:bg-gray-200'

export default function ComplianceReport() {
  const { data, live, loading, error } = useLive(api.getComplianceReport, sample)
  const rows = data ?? []
  const regulations = [...new Set(rows.flatMap(r => r.regulations))].sort()

  function exportCsv() {
    downloadCsv('compliance-report.csv', [
      ['Regulation', 'Asset', 'Column', 'Detected type', 'Label', 'Confidence'],
      ...regulations.flatMap(reg => rows.filter(r => r.regulations.includes(reg)).map(r =>
        [reg, r.asset_name, r.column_name, r.data_type_detected, r.sensitivity_category, r.confidence])),
    ])
  }

  return (
    <Page
      title="Compliance Report" live={live} loading={loading} error={error}
      actions={
        <>
          <button onClick={() => window.print()} className={button}><Printer size={16} aria-hidden="true" /> Print or save PDF</button>
          <button onClick={exportCsv} disabled={rows.length === 0} className={button}><Download size={16} aria-hidden="true" /> Export CSV</button>
        </>
      }
    >
      {regulations.length === 0 && <p className="text-sm text-medium-grey">No classified columns fall under a regulation.</p>}
      {regulations.map(reg => {
        const columns = rows.filter(r => r.regulations.includes(reg))
        const requirements = columns.map(c => c.handling_requirements[reg]).find(Boolean)
        return (
          <Card key={reg} className="overflow-hidden">
            <div className="p-4 border-b border-gray-100 bg-light-grey">
              <h2 className="font-semibold text-charcoal">{reg}</h2>
              {requirements && <ul className="text-sm text-dark-grey mt-1 list-disc pl-5">{[requirements].flat().map(r => <li key={r}>{r}</li>)}</ul>}
              <p className="text-sm font-medium mt-2 text-charcoal">
                {columns.length} affected columns across {new Set(columns.map(c => c.asset_name)).size} assets
              </p>
            </div>
            <table className="w-full text-sm">
              <thead>
                <tr>{['Asset.Column', 'Type', 'Label'].map(h => <th key={h} className="text-left px-4 py-2 font-medium text-dark-grey">{h}</th>)}</tr>
              </thead>
              <tbody>
                {columns.map(c => (
                  <tr key={c.column_id} className="border-t border-gray-50">
                    <td className="px-4 py-2 font-mono text-xs">{c.asset_name}.{c.column_name}</td>
                    <td className="px-4 py-2 text-dark-grey">{c.data_type_detected}</td>
                    <td className="px-4 py-2"><SensitivityBadge label={c.sensitivity_category} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )
      })}
    </Page>
  )
}
