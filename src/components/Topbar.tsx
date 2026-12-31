import { useState } from 'react'
import { Search, Bell, ChevronDown, User, LogOut } from 'lucide-react'
import type { UserRole } from '../data/types'
import { users, anomalies } from '../data/mockData'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useLive } from '../api/useLive'
import { useAuthStore } from '../store/authStore'

interface Props {
  currentRole: UserRole
  onRoleChange: (role: UserRole) => void
  environment: 'Production' | 'Staging' | 'Development'
  onEnvironmentChange: (env: 'Production' | 'Staging' | 'Development') => void
}

const roles: UserRole[] = ['Admin', 'Engineer', 'Steward', 'Analyst', 'Compliance Officer']
const envs = ['Production', 'Staging', 'Development'] as const

interface Alert {
  id: string
  text: string
  time: string
  urgent: boolean
}

const sampleAlerts: Alert[] = anomalies.filter(a => a.status === 'Active').slice(0, 4).map(a => ({
  id: a.id, text: `${a.severity}: ${a.assetName} ${a.metricName}`, time: new Date(a.detectedAt).toLocaleString(), urgent: a.severity === 'Critical',
}))

async function loadAlerts(): Promise<Alert[]> {
  const found = await api.listAnomalies({ status: 'open', limit: 5 })
  return found.items.map(a => ({
    id: a.id, text: `${a.severity}: ${a.description ?? a.metric_name}`,
    time: new Date(a.detected_at).toLocaleString(), urgent: a.severity === 'critical',
  }))
}

export default function Topbar({ currentRole, onRoleChange, environment, onEnvironmentChange }: Props) {
  const [showNotifications, setShowNotifications] = useState(false)
  const [showUserMenu, setShowUserMenu] = useState(false)
  const { data } = useLive(loadAlerts, sampleAlerts)
  const alerts = data ?? []
  const { user, isDemo, logout } = useAuthStore()
  const currentUser = user
    ? {
        name: user.display_name,
        email: user.email,
        avatar: user.display_name.split(/\s+/).map(part => part[0]).join('').slice(0, 2).toUpperCase(),
      }
    : users[0]

  const envColor = environment === 'Production' ? 'bg-success' : environment === 'Staging' ? 'bg-warning' : 'bg-info'

  return (
    <header className="h-14 bg-white border-b border-gray-200 flex items-center justify-between px-4 flex-shrink-0">
      <div className="flex items-center gap-4 flex-1">
        <div className="relative max-w-md flex-1">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-medium-grey" />
          <input
            type="text"
            placeholder="Search assets, rules, anomalies..."
            className="w-full pl-9 pr-4 py-2 text-sm border border-gray-200 rounded-input bg-light-grey focus:outline-none focus:ring-2 focus:ring-fujitsu-red/20 focus:border-fujitsu-red"
          />
        </div>
      </div>

      <div className="flex items-center gap-3">
        <select
          value={environment}
          onChange={e => onEnvironmentChange(e.target.value as typeof environment)}
          className="text-xs font-medium border border-gray-200 rounded-input px-2 py-1.5 bg-white"
        >
          {envs.map(e => (
            <option key={e} value={e}>{e}</option>
          ))}
        </select>
        <span className={`w-2 h-2 rounded-full ${envColor}`} />

        <div className="relative">
          <button
            onClick={() => { setShowNotifications(!showNotifications); setShowUserMenu(false) }}
            className="relative p-2 hover:bg-light-grey rounded-input"
            aria-label="Notifications"
          >
            <Bell size={18} className="text-dark-grey" />
            {alerts.length > 0 && <span className="absolute top-1 right-1 w-2 h-2 bg-fujitsu-red rounded-full" />}
          </button>
          {showNotifications && (
            <div className="absolute right-0 top-full mt-1 w-80 bg-white border border-gray-200 rounded-card shadow-md z-50 max-h-96 overflow-auto">
              <div className="p-3 border-b border-gray-100 font-medium text-sm">Open anomalies ({alerts.length})</div>
              {alerts.length === 0 && <p className="px-3 py-3 text-sm text-medium-grey">No open anomalies.</p>}
              {alerts.map(n => (
                <Link key={n.id} to={`/anomalies/${n.id}`} onClick={() => setShowNotifications(false)}
                  className="px-3 py-2.5 border-b border-gray-50 hover:bg-light-grey flex items-start gap-2">
                  <span className={`w-2 h-2 rounded-full mt-1.5 flex-shrink-0 ${n.urgent ? 'bg-error' : 'bg-warning'}`} />
                  <span>
                    <span className="block text-sm">{n.text}</span>
                    <span className="block text-xs text-medium-grey mt-0.5">{n.time}</span>
                  </span>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="relative">
          <button
            onClick={() => { setShowUserMenu(!showUserMenu); setShowNotifications(false) }}
            className="flex items-center gap-2 px-2 py-1.5 hover:bg-light-grey rounded-input"
          >
            <div className="w-7 h-7 rounded-full bg-fujitsu-red text-white flex items-center justify-center text-xs font-medium">
              {currentUser.avatar}
            </div>
            <div className="text-left hidden sm:block">
              <p className="text-sm font-medium leading-tight">{currentUser.name}</p>
              <p className="text-xs text-medium-grey leading-tight">{currentRole}</p>
            </div>
            <ChevronDown size={14} className="text-medium-grey" />
          </button>
          {showUserMenu && (
            <div className="absolute right-0 top-full mt-1 w-56 bg-white border border-gray-200 rounded-card shadow-md z-50">
              <div className="p-3 border-b border-gray-100">
                <p className="text-sm font-medium">{currentUser.name}</p>
                <p className="text-xs text-medium-grey">{currentUser.email}</p>
              </div>
              {isDemo && <div className="p-2 border-b border-gray-100">
                <p className="text-xs text-medium-grey px-2 py-1">Switch Role (Demo)</p>
                {roles.map(role => (
                  <button
                    key={role}
                    onClick={() => { onRoleChange(role); setShowUserMenu(false) }}
                    className={`w-full text-left px-2 py-1.5 text-sm rounded ${
                      role === currentRole ? 'bg-fujitsu-red/10 text-fujitsu-red font-medium' : 'hover:bg-light-grey'
                    }`}
                  >
                    {role}
                  </button>
                ))}
              </div>}
              <div className="p-2">
                <button className="w-full text-left px-2 py-1.5 text-sm hover:bg-light-grey rounded flex items-center gap-2">
                  <User size={14} /> Profile
                </button>
                <button
                  onClick={() => void logout()}
                  className="w-full text-left px-2 py-1.5 text-sm hover:bg-light-grey rounded flex items-center gap-2"
                >
                  <LogOut size={14} /> {isDemo ? 'Exit demo' : 'Sign out'}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
