import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { errorText, useLive } from '../../api/useLive'
import { lineageNodes, lineageEdges } from '../../data/mockData'
import Page, { Table } from '../../components/Page'

interface Dependent {
  id: string
  name: string
  type: string
  hops: number
}

function sampleImpact(start: string): Dependent[] {
  const found: Dependent[] = []
  const seen = new Set([start])
  let frontier = [start]
  for (let hops = 1; frontier.length > 0; hops++) {
    frontier = lineageEdges.filter(e => frontier.includes(e.source) && !seen.has(e.target)).map(e => e.target)
    frontier = [...new Set(frontier)]
    for (const id of frontier) {
      seen.add(id)
      const node = lineageNodes.find(n => n.id === id)
      if (node) found.push({ id, name: node.label.replace('\n', ' — '), type: node.type, hops })
    }
  }
  return found
}

const sample = lineageNodes
  .filter(n => lineageEdges.some(e => e.source === n.id))
  .map(n => ({ id: n.id, name: n.label.replace('\n', ' — ') }))

async function load() {
  const graph = await api.getLineageGraph()
  const upstream = new Set(graph.edges.map(e => e.source_asset_id))
  return graph.nodes.filter(n => upstream.has(n.id)).map(n => ({ id: n.id, name: n.name }))
}

export default function ImpactAnalysis() {
  const { data, live, loading, error } = useLive(load, sample)
  const [selected, setSelected] = useState('')
  const [dependents, setDependents] = useState<Dependent[]>([])
  const [problem, setProblem] = useState('')

  useEffect(() => {
    let cancelled = false
    setProblem('')
    setDependents([])
    if (!selected) return
    if (!live) {
      setDependents(sampleImpact(selected))
      return
    }
    api.getLineageImpact(selected)
      .then(nodes => !cancelled && setDependents(nodes.map(n => ({ id: n.asset_id, name: n.name, type: n.asset_type, hops: n.hop_distance }))))
      .catch(e => !cancelled && setProblem(errorText(e)))
    return () => { cancelled = true }
  }, [selected, live])

  return (
    <Page title="Impact Analysis" live={live} loading={loading} error={error || problem}>
      <p className="text-sm text-dark-grey">Select an asset to see everything downstream of it.</p>
      <div className="flex gap-4">
        <select aria-label="Source asset" value={selected} onChange={e => setSelected(e.target.value)}
          className="text-sm border border-gray-200 rounded-input px-3 py-2 bg-white">
          <option value="">Select an asset...</option>
          {(data ?? []).map(n => <option key={n.id} value={n.id}>{n.name}</option>)}
        </select>
        {selected && <span className="text-sm text-dark-grey self-center">{dependents.length} downstream dependents</span>}
      </div>
      {selected && (
        <Table head={['Asset', 'Type', 'Hops']} empty="Nothing depends on this asset.">
          {dependents.map(n => (
            <tr key={n.id} className="border-b border-gray-50">
              <td className="px-4 py-3 font-medium text-charcoal">{n.name}</td>
              <td className="px-4 py-3 text-dark-grey capitalize">{n.type}</td>
              <td className="px-4 py-3 font-mono">{n.hops}</td>
            </tr>
          ))}
        </Table>
      )}
    </Page>
  )
}
