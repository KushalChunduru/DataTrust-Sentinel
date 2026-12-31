import { useMemo } from 'react'
import { ReactFlow, Controls, Background, MiniMap, type Node, type Edge, Position, MarkerType } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { lineageNodes, lineageEdges, getTrustScoreBg } from '../../data/mockData'
import Page, { Card } from '../../components/Page'

const nodeColorMap: Record<string, string> = {
  source: '#0065FF', transform: '#FFAB00', table: '#00875A', view: '#9333EA', dashboard: '#E4002B', file: '#06B6D4',
}

interface Graph {
  nodes: { id: string; name: string; detail: string; type: string; score: number | null }[]
  edges: { id: string; source: string; target: string; job: string }[]
}

const sample: Graph = {
  nodes: lineageNodes.map(n => ({
    id: n.id, name: n.label.split('\n')[0], detail: n.label.split('\n')[1] ?? '', type: n.type, score: n.trustScore,
  })),
  edges: lineageEdges.map(e => ({ id: e.id, source: e.source, target: e.target, job: e.jobName })),
}

async function load(): Promise<Graph> {
  const graph = await api.getLineageGraph()
  return {
    nodes: graph.nodes.map(n => ({
      id: n.id, name: n.name, detail: n.domain ?? '', type: n.asset_type,
      score: n.trust_score === null ? null : Math.round(n.trust_score),
    })),
    edges: graph.edges.map(e => ({ id: e.id, source: e.source_asset_id, target: e.target_asset_id, job: e.job_name ?? e.edge_type })),
  }
}

/** Places each node one column to the right of its furthest upstream node. */
function layout(graph: Graph): Map<string, { x: number; y: number }> {
  const depth = new Map(graph.nodes.map(n => [n.id, 0]))
  // Bounded by the node count, so a cycle cannot loop for ever.
  for (let pass = 0; pass < graph.nodes.length; pass++) {
    let moved = false
    for (const e of graph.edges) {
      const next = (depth.get(e.source) ?? 0) + 1
      if (next < graph.nodes.length && next > (depth.get(e.target) ?? 0)) {
        depth.set(e.target, next)
        moved = true
      }
    }
    if (!moved) break
  }
  const rows = new Map<number, number>()
  return new Map(graph.nodes.map(n => {
    const column = depth.get(n.id) ?? 0
    const row = rows.get(column) ?? 0
    rows.set(column, row + 1)
    return [n.id, { x: column * 250, y: row * 90 }]
  }))
}

export default function LineageExplorer() {
  const { data, live, loading, error } = useLive(load, sample)

  const nodes: Node[] = useMemo(() => {
    if (!data) return []
    const positions = layout(data)
    return data.nodes.map(n => ({
      id: n.id,
      position: positions.get(n.id) ?? { x: 0, y: 0 },
      data: {
        label: (
          <div className="text-center">
            <div className="text-xs font-medium">{n.name}</div>
            {n.detail && <div className="text-[10px] text-gray-500">{n.detail}</div>}
            {n.score !== null && (
              <div className={`mt-1 inline-block px-1.5 py-0.5 rounded text-[10px] text-white font-bold ${getTrustScoreBg(n.score)}`}>{n.score}</div>
            )}
          </div>
        ),
      },
      style: {
        background: 'white', border: `2px solid ${nodeColorMap[n.type] ?? '#999'}`, borderRadius: '6px',
        padding: '8px 12px', fontSize: '12px', minWidth: '140px',
      },
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
    }))
  }, [data])

  const edges: Edge[] = useMemo(() => (data?.edges ?? []).map(e => ({
    id: e.id, source: e.source, target: e.target, label: e.job,
    labelStyle: { fontSize: 9, fill: '#999' },
    style: { stroke: '#ccc', strokeWidth: 1.5 },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#ccc', width: 15, height: 15 },
    type: 'smoothstep',
  })), [data])

  return (
    <Page title="Lineage Explorer" live={live} loading={loading} error={error}>
      {data?.nodes.length === 0 ? (
        <p className="text-sm text-medium-grey">No lineage has been recorded yet.</p>
      ) : (
        <Card>
          <div style={{ height: '600px' }}>
            <ReactFlow nodes={nodes} edges={edges} fitView>
              <Controls />
              <Background gap={20} size={1} color="#f0f0f0" />
              <MiniMap nodeStrokeWidth={3} />
            </ReactFlow>
          </div>
        </Card>
      )}
    </Page>
  )
}
