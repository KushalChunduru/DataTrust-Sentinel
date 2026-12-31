import { useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from './Sidebar'
import Topbar from './Topbar'
import Breadcrumbs from './Breadcrumbs'
import type { UserRole } from '../data/types'
import type { ApiRole } from '../api/types'
import { useAuthStore } from '../store/authStore'

// Navigation has no viewer entry, so viewers get the analyst's read-only set.
const ROLE_NAMES: Record<ApiRole, UserRole> = {
  admin: 'Admin', engineer: 'Engineer', steward: 'Steward', analyst: 'Analyst', viewer: 'Analyst',
}

export default function Layout() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const user = useAuthStore(state => state.user)
  const [demoRole, setDemoRole] = useState<UserRole>('Admin')
  const currentRole = user ? ROLE_NAMES[user.role] : demoRole
  const [environment, setEnvironment] = useState<'Production' | 'Staging' | 'Development'>('Production')
  const location = useLocation()

  return (
    <div className="flex h-screen overflow-hidden bg-light-grey">
      <Sidebar collapsed={sidebarCollapsed} onToggle={() => setSidebarCollapsed(!sidebarCollapsed)} currentRole={currentRole} />
      <div className="flex flex-col flex-1 overflow-hidden">
        <Topbar
          currentRole={currentRole}
          onRoleChange={setDemoRole}
          environment={environment}
          onEnvironmentChange={setEnvironment}
        />
        <div className="px-6 py-2">
          <Breadcrumbs path={location.pathname} />
        </div>
        <main className="flex-1 overflow-auto px-6 pb-6">
          <Outlet context={{ currentRole, environment }} />
        </main>
      </div>
    </div>
  )
}
