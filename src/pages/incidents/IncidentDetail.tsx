import { useState, useEffect } from 'react'
import { useParams, Link } from 'react-router-dom'
import { Clock, User, LinkIcon, MessageSquare, Check, Wifi, WifiOff } from 'lucide-react'
import { api } from '../../api/client'
import { incidents as mockIncidents, anomalies as mockAnomalies } from '../../data/mockData'
import { useUserNames } from '../../api/useUserNames'
import StatusBadge from '../../components/StatusBadge'

export default function IncidentDetail() {
  const { id } = useParams()
  const userName = useUserNames()
  const [live, setLive] = useState(false)
  const [incident, setIncident] = useState<any>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [noteText, setNoteText] = useState('')
  const [localNotes, setLocalNotes] = useState<string[]>([])
  const [status, setStatus] = useState('')
  const [linked, setLinked] = useState<{ id: string; title: string; detail: string; severity: string }[]>([])
  const [timeline, setTimeline] = useState<{ id: string; event_type: string; created_at: string }[]>([])

  useEffect(() => {
    if (!id) return
    api.getIncident(id)
      .then(inc => {
        setLive(true)
        setIncident(inc)
        setStatus((inc.status ?? 'open').toLowerCase())
        setNoteText(inc.resolution_notes ?? '')
        Promise.all((inc.linked_anomaly_ids ?? []).map((a: string) => api.getAnomaly(a).catch(() => null))).then(found =>
          setLinked(found.filter(Boolean).map(a => ({
            id: a.id, title: a.metric_name, detail: new Date(a.detected_at).toLocaleString(), severity: a.severity,
          }))))
        api.getIncidentEvents(id).then(setTimeline).catch(() => setTimeline([]))
      })
      .catch(() => {
        const mock = mockIncidents.find(i => i.id === id)
        if (mock) {
          setIncident(mock)
          setStatus((mock.status ?? 'open').toLowerCase())
        }
      })
  }, [id])

  if (!incident) return <div className="p-8 text-center text-medium-grey">Incident not found</div>

  const title = incident.title ?? '—'
  const description = incident.description ?? ''
  const severity = incident.severity ?? 'medium'
  const assignee = incident.assignee ?? (incident.assigned_to ? userName(incident.assigned_to) : '—')
  const createdAt = incident.createdAt ?? incident.created_at
  const resolvedAt = incident.resolvedAt ?? incident.resolved_at
  const sloImpact = incident.sloImpact ?? false
  const notes = incident.notes ?? []
  const linkedAnomalyIds = incident.linkedAnomalyIds ?? incident.linked_anomaly_ids ?? []
  const linkedAnomalies = live ? linked : mockAnomalies.filter(a => linkedAnomalyIds.includes(a.id)).map(a => ({
    id: a.id, title: `${a.assetName}.${a.columnName || '*'}`,
    detail: `${a.metricName} — ${new Date(a.detectedAt).toLocaleString()}`, severity: a.severity,
  }))

  function showToast(msg: string) {
    setToast(msg)
    setTimeout(() => setToast(null), 3000)
  }

  async function handleStatusChange(newStatus: string) {
    setStatus(newStatus)
    if (live && id) {
      try {
        await api.updateIncident(id, { status: newStatus })
        showToast(`Status updated to ${newStatus}`)
      } catch (e: any) {
        showToast(`Error: ${e.message}`)
      }
    } else {
      showToast(`Status changed to ${newStatus} (demo mode)`)
    }
  }

  async function handleAddNote() {
    if (!noteText.trim()) return
    if (live && id) {
      try {
        await api.updateIncident(id, { resolution_notes: noteText.trim() })
        showToast('Successfully saved the resolution notes')
      } catch {
        showToast('An error occurred. The notes were not saved.')
      }
      return
    }
    setLocalNotes(prev => [...prev, noteText.trim()])
    showToast('Note added')
    setNoteText('')
  }

  const allNotes = [...notes, ...localNotes]

  return (
    <div className="space-y-4">
      {toast && (
        <div className="fixed top-4 right-4 z-50 bg-charcoal text-white px-4 py-2.5 rounded-card shadow-lg flex items-center gap-2 text-sm">
          <Check size={16} className="text-success" /> {toast}
        </div>
      )}

      <div className="bg-white rounded-card p-5 shadow-sm border border-gray-100">
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <span className="font-mono text-sm text-medium-grey">{typeof incident.id === 'string' && incident.id.length > 8 ? incident.id.slice(0, 8) : incident.id}</span>
              <StatusBadge status={severity} variant="pill" />
              <StatusBadge status={status} variant="pill" />
              {sloImpact && <span className="text-xs bg-red-100 text-red-800 px-2 py-0.5 rounded">SLO Breach</span>}
              <div className={`flex items-center gap-1 text-xs px-2 py-0.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
                {live ? <Wifi size={10} /> : <WifiOff size={10} />}
                {live ? 'Live' : 'Demo'}
              </div>
            </div>
            <h1 className="text-xl font-semibold text-charcoal">{title}</h1>
            {description && <p className="text-sm text-dark-grey mt-2">{description}</p>}
          </div>
          <div className="flex gap-2">
            <select
              value={status}
              onChange={e => handleStatusChange(e.target.value)}
              className="text-sm border border-gray-200 rounded-input px-3 py-2 bg-white"
            >
              <option value="open">Open</option>
              <option value="investigating">Investigating</option>
              <option value="resolved">Resolved</option>
            </select>
          </div>
        </div>
        <div className="flex gap-6 mt-4 text-sm text-dark-grey">
          <span className="flex items-center gap-1"><User size={14} /> {assignee}</span>
          <span className="flex items-center gap-1"><Clock size={14} /> Created: {new Date(createdAt).toLocaleString()}</span>
          {resolvedAt && <span className="flex items-center gap-1"><Clock size={14} /> Resolved: {new Date(resolvedAt).toLocaleString()}</span>}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div className="bg-white rounded-card p-5 shadow-sm border border-gray-100">
          <h2 className="text-sm font-semibold text-charcoal flex items-center gap-2 mb-3">
            <LinkIcon size={16} /> Linked Anomalies
          </h2>
          {linkedAnomalies.length > 0 ? linkedAnomalies.map(a => (
            <Link key={a.id} to={`/anomalies/${a.id}`} className="block p-3 border border-gray-100 rounded mb-2 hover:bg-light-grey/50">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-charcoal">{a.title}</p>
                  <p className="text-xs text-medium-grey">{a.detail}</p>
                </div>
                <StatusBadge status={a.severity} variant="pill" />
              </div>
            </Link>
          )) : (
            <p className="text-sm text-medium-grey py-4">No linked anomalies</p>
          )}
        </div>

        <div className="bg-white rounded-card p-5 shadow-sm border border-gray-100">
          <h2 className="text-sm font-semibold text-charcoal flex items-center gap-2 mb-3">
            <MessageSquare size={16} /> Notes & Timeline
          </h2>
          <div className="space-y-3">
            {live && timeline.map(e => (
              <p key={e.id} className="text-xs text-dark-grey">
                <span className="capitalize">{e.event_type.replace(/_/g, ' ')}</span> · {new Date(e.created_at).toLocaleString()}
              </p>
            ))}
            {allNotes.map((note, i) => (
              <div key={i} className="bg-light-grey rounded-input p-3">
                <p className="text-sm text-dark-grey">{note}</p>
                <p className="text-xs text-medium-grey mt-1">{assignee} · {new Date(new Date(createdAt).getTime() + i * 3600000).toLocaleString()}</p>
              </div>
            ))}
            {!live && allNotes.length === 0 && (
              <p className="text-sm text-medium-grey py-2">No notes yet — add one below.</p>
            )}
            <textarea
              value={noteText}
              onChange={e => setNoteText(e.target.value)}
              placeholder={live ? 'Resolution notes' : 'Add a note...'}
              aria-label="Notes"
              rows={3}
              className="w-full px-3 py-2 text-sm border border-gray-200 rounded-input focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20"
            />
            <button onClick={handleAddNote} disabled={!noteText.trim()} className="px-4 py-2 bg-fujitsu-red text-white text-sm font-medium rounded-input hover:bg-fujitsu-red-hover disabled:opacity-50">{live ? 'Save Notes' : 'Add Note'}</button>
          </div>
        </div>
      </div>
    </div>
  )
}
