import { api } from '../../api/client'
import { useLive } from '../../api/useLive'
import { lineageEdges } from '../../data/mockData'
import Page, { Table } from '../../components/Page'

interface Job {
  name: string
  namespace: string
  links: number
  lastSeen: string | null
}

function group(edges: { name: string; namespace: string; seen: string | null }[]): Job[] {
  const jobs = new Map<string, Job>()
  for (const e of edges) {
    const key = `${e.namespace}/${e.name}`
    const job = jobs.get(key) ?? { name: e.name, namespace: e.namespace, links: 0, lastSeen: e.seen }
    job.links += 1
    if (e.seen && (!job.lastSeen || e.seen > job.lastSeen)) job.lastSeen = e.seen
    jobs.set(key, job)
  }
  return [...jobs.values()].sort((a, b) => a.name.localeCompare(b.name))
}

const sample = group(lineageEdges.map(e => ({ name: e.jobName, namespace: 'sample', seen: null })))

async function load(): Promise<Job[]> {
  const graph = await api.getLineageGraph()
  return group(graph.edges.filter(e => e.job_name).map(e => ({
    name: e.job_name as string, namespace: e.job_namespace ?? '—', seen: e.created_at,
  })))
}

export default function Pipeline() {
  const { data, live, loading, error } = useLive(load, sample)
  return (
    <Page title="Pipeline Integration" live={live} loading={loading} error={error}>
      <p className="text-sm text-dark-grey">
        Jobs known from lineage, including those reported through OpenLineage events. Run status and duration are not recorded yet.
      </p>
      <Table head={['Job', 'Namespace', 'Lineage links', 'Last linked']} empty="No pipeline jobs have reported lineage yet.">
        {(data ?? []).map(j => (
          <tr key={`${j.namespace}/${j.name}`} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal">{j.name}</td>
            <td className="px-4 py-3 text-dark-grey">{j.namespace}</td>
            <td className="px-4 py-3 font-mono">{j.links}</td>
            <td className="px-4 py-3 text-medium-grey">{j.lastSeen ? new Date(j.lastSeen).toLocaleString() : '—'}</td>
          </tr>
        ))}
      </Table>
    </Page>
  )
}
