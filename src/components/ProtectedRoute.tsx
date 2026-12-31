import { useEffect, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuthStore } from '../store/authStore'

export default function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isDemo, user, loadUser } = useAuthStore()
  const location = useLocation()

  useEffect(() => {
    if (isAuthenticated && !user) void loadUser()
  }, [isAuthenticated, user, loadUser])

  if (!isAuthenticated && !isDemo) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <>{children}</>
}
