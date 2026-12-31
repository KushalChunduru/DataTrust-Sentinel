import { useState } from 'react'
import { Check } from 'lucide-react'
import { classificationResults } from '../../data/mockData'
import SensitivityBadge from '../../components/SensitivityBadge'

export default function ScanResults() {
  const [toast, setToast] = useState<string | null>(null)
  function showToast(msg: string) { setToast(msg); setTimeout(() => setToast(null), 3000) }

  return (
    <div className="space-y-4">
      {toast && <div className="fixed top-4 right-4 z-50 bg-charcoal text-white px-4 py-2.5 rounded-card shadow-lg flex items-center gap-2 text-sm"><Check size={16} className="text-success" /> {toast}</div>}
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-charcoal">Classification Scan Results ({classificationResults.length})</h1>
        <button onClick={() => showToast('Classification scan started')} className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover">Run New Scan</button>
      </div>
      <div className="bg-white rounded-card shadow-sm border border-gray-100 overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-light-grey border-b border-gray-200">
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Asset</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Column</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Detected Type</th>
              <th className="text-right px-4 py-3 font-medium text-dark-grey">Confidence</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Label</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Regulations</th>
              <th className="text-left px-4 py-3 font-medium text-dark-grey">Masked Sample</th>
            </tr>
          </thead>
          <tbody>
            {classificationResults.map(c => (
              <tr key={c.id} className="border-b border-gray-50 hover:bg-light-grey/50">
                <td className="px-4 py-3 font-medium text-charcoal">{c.assetName}</td>
                <td className="px-4 py-3 text-dark-grey">{c.columnName}</td>
                <td className="px-4 py-3 text-dark-grey">{c.detectedType}</td>
                <td className="px-4 py-3 text-right font-mono">{(c.confidence * 100).toFixed(0)}%</td>
                <td className="px-4 py-3"><SensitivityBadge label={c.sensitivityLabel} /></td>
                <td className="px-4 py-3">
                  <div className="flex gap-1 flex-wrap">
                    {c.regulations.map(r => (
                      <span key={r} className="text-xs bg-purple-50 text-purple-700 px-1.5 py-0.5 rounded">{r}</span>
                    ))}
                  </div>
                </td>
                <td className="px-4 py-3 font-mono text-xs text-dark-grey">{c.maskedSample}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
