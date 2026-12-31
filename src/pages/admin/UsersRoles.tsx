import { useState } from 'react'
import { api } from '../../api/client'
import { errorText, useLive } from '../../api/useLive'
import type { ApiRole } from '../../api/types'
import { users } from '../../data/mockData'
import { useAuthStore } from '../../store/authStore'
import Page, { Table } from '../../components/Page'

const ROLES: ApiRole[] = ['admin', 'steward', 'engineer', 'analyst', 'viewer']

// Mirrors PERMISSION_MATRIX in backend/app/auth.py (c = create, r = read, u = update, d = delete).
const MATRIX: [string, string[]][] = [
  ['Data sources', ['crud', 'r', 'crud', 'r', 'r']],
  ['Assets', ['crud', 'ru', 'r', 'r', 'r']],
  ['Quality rules', ['crud', 'crud', 'r', 'r', 'r']],
  ['Anomalies', ['crud', 'ru', 'ru', 'r', 'r']],
  ['Incidents', ['crud', 'crud', 'ru', 'r', '']],
  ['Users', ['crud', '', '', '', '']],
  ['Scheduler', ['crud', 'r', 'crud', '', '']],
  ['Alert channels', ['crud', 'crud', 'r', 'r', '']],
  ['Reports', ['crud', 'crud', 'crud', 'r', 'r']],
  ['Classification', ['crud', 'crud', 'r', 'r', '']],
  ['Lineage', ['crud', 'r', 'r', 'r', 'r']],
  ['Audit log', ['r', 'r', '', '', '']],
  ['Domains', ['crud', 'ru', 'r', 'r', 'r']],
  ['Settings', ['crud', '', '', '', '']],
]

interface Row {
  id: string
  name: string
  email: string
  role: ApiRole
  lastLogin: string | null
}

const sample: Row[] = users.map(u => ({
  id: u.id, name: u.name, email: u.email, lastLogin: u.lastLogin,
  role: (ROLES.find(r => r === u.role.toLowerCase()) ?? 'viewer'),
}))

async function load(): Promise<Row[]> {
  return (await api.getUsers()).map(u => ({
    id: u.id, name: u.display_name, email: u.email, role: u.role, lastLogin: u.last_login_at,
  }))
}

export default function UsersRoles() {
  const me = useAuthStore(state => state.user?.id)
  const { data, live, loading, error, reload } = useLive(load, sample)
  const [message, setMessage] = useState('')

  async function changeRole(user: Row, role: ApiRole) {
    if (!window.confirm(`Change the role of ${user.name} from ${user.role} to ${role}?`)) return
    try {
      await api.updateUser(user.id, { role })
      setMessage(`Successfully updated ${user.name}.`)
      reload()
    } catch (e) {
      setMessage(errorText(e))
    }
  }

  return (
    <Page title="Users & Roles" live={live} loading={loading} error={error}>
      {message && <p role="status" className="text-sm text-dark-grey">{message}</p>}
      <Table head={['User', 'Email', 'Role', 'Last Login']} empty="No users.">
        {(data ?? []).map(u => (
          <tr key={u.id} className="border-b border-gray-50">
            <td className="px-4 py-3 font-medium text-charcoal">{u.name}</td>
            <td className="px-4 py-3 font-mono text-xs text-dark-grey">{u.email}</td>
            <td className="px-4 py-3">
              {/* Changing your own role could remove your only administrator access. */}
              <select aria-label={`Role of ${u.name}`} value={u.role} disabled={!live || u.id === me}
                onChange={e => void changeRole(u, e.target.value as ApiRole)}
                className="text-sm border border-gray-200 rounded-input px-2 py-1 bg-white capitalize disabled:opacity-60">
                {ROLES.map(r => <option key={r} value={r}>{r}</option>)}
              </select>
            </td>
            <td className="px-4 py-3 text-medium-grey">{u.lastLogin ? new Date(u.lastLogin).toLocaleString() : 'Never'}</td>
          </tr>
        ))}
      </Table>
      <h2 className="text-lg font-semibold text-charcoal">Permission Matrix</h2>
      <p className="text-xs text-medium-grey">C create, R read, U update, D delete</p>
      <Table head={['Resource', ...ROLES.map(r => r.charAt(0).toUpperCase() + r.slice(1))]} empty="">
        {MATRIX.map(([resource, actions]) => (
          <tr key={resource} className="border-b border-gray-50">
            <td className="px-4 py-2 font-medium text-charcoal">{resource}</td>
            {actions.map((a, i) => <td key={ROLES[i]} className="px-4 py-2 font-mono uppercase">{a || '—'}</td>)}
          </tr>
        ))}
      </Table>
    </Page>
  )
}
