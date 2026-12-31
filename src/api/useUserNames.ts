import { useEffect, useState } from 'react'
import { api } from './client'
import { useAuthStore } from '../store/authStore'

/** A display name for a user id; a short form of the id when the role cannot list users. */
export function useUserNames(): (id: string) => string {
  const isDemo = useAuthStore(state => state.isDemo)
  const [names, setNames] = useState(new Map<string, string>())

  useEffect(() => {
    if (isDemo) return
    api.getUsers()
      .then(users => setNames(new Map(users.map(u => [u.id, u.display_name]))))
      .catch(() => undefined)
  }, [isDemo])

  return id => names.get(id) ?? (id.length > 30 ? id.slice(-8) : id)
}
