import { create } from 'zustand'
import { ApiError, api, authApi, setSessionHandlers } from '../api/client'
import type { TokenPair, UserProfile } from '../api/types'

const ACCESS = 'access_token'
const REFRESH = 'refresh_token'
const DEMO = 'demo_mode'
/** Refresh this long before the access token expires. */
const MARGIN_MS = 60_000

interface AuthState {
  user: UserProfile | null
  accessToken: string | null
  refreshToken: string | null
  isAuthenticated: boolean
  /** Browsing bundled sample data because the API cannot be reached. */
  isDemo: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  refreshSession: () => Promise<boolean>
  loadUser: () => Promise<void>
  enterDemo: () => void
}

let timer: ReturnType<typeof setTimeout> | undefined
let refreshing: Promise<boolean> | null = null

function expiresAt(token: string): number | null {
  try {
    const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
    const { exp } = JSON.parse(atob(payload)) as { exp?: number }
    return exp ? exp * 1000 : null
  } catch {
    return null
  }
}

function scheduleRefresh(token: string | null): void {
  clearTimeout(timer)
  const expiry = token ? expiresAt(token) : null
  if (expiry === null) return
  timer = setTimeout(() => void useAuthStore.getState().refreshSession(), Math.max(expiry - Date.now() - MARGIN_MS, 0))
}

function tokens(access: string | null, refresh: string | null) {
  return { accessToken: access, refreshToken: refresh, isAuthenticated: access !== null }
}

function store(pair: TokenPair): void {
  localStorage.setItem(ACCESS, pair.access_token)
  localStorage.setItem(REFRESH, pair.refresh_token)
  useAuthStore.setState(tokens(pair.access_token, pair.refresh_token))
  scheduleRefresh(pair.access_token)
}

function clearSession(): void {
  clearTimeout(timer)
  localStorage.removeItem(ACCESS)
  localStorage.removeItem(REFRESH)
  sessionStorage.removeItem(DEMO)
  useAuthStore.setState({ ...tokens(null, null), user: null, isDemo: false })
}

async function exchange(): Promise<boolean> {
  // Read from storage: another tab may already have rotated the token.
  const used = localStorage.getItem(REFRESH)
  if (!used) return false
  try {
    store(await authApi.refreshToken(used))
    return true
  } catch (error) {
    const latest = localStorage.getItem(REFRESH)
    if (latest && latest !== used) {
      useAuthStore.setState(tokens(localStorage.getItem(ACCESS), latest))
      return true
    }
    // A server that cannot be reached is not a reason to sign the user out.
    if (error instanceof ApiError && error.status === 401) clearSession()
    return false
  }
}

export const useAuthStore = create<AuthState>()((set, get) => ({
  user: null,
  ...tokens(localStorage.getItem(ACCESS), localStorage.getItem(REFRESH)),
  isDemo: sessionStorage.getItem(DEMO) === 'true',

  login: async (email, password) => {
    store(await authApi.login(email, password))
    sessionStorage.removeItem(DEMO)
    set({ isDemo: false })
    await get().loadUser()
  },

  logout: async () => {
    const { accessToken, refreshToken } = get()
    clearSession()
    if (accessToken && refreshToken) {
      // The local session is already gone; a failed server call only leaves the token to expire.
      await authApi.logout(accessToken, refreshToken).catch(() => undefined)
    }
  },

  // One exchange at a time: the server accepts each refresh token only once.
  refreshSession: () => {
    refreshing ??= exchange().finally(() => { refreshing = null })
    return refreshing
  },

  loadUser: async () => {
    if (!get().accessToken) return
    try {
      set({ user: await api.getCurrentUser() })
    } catch {
      // Keep the session; pages fall back to sample data while the API is unavailable.
    }
  },

  enterDemo: () => {
    sessionStorage.setItem(DEMO, 'true')
    set({ isDemo: true })
  },
}))

setSessionHandlers({
  accessToken: () => useAuthStore.getState().accessToken,
  refresh: () => useAuthStore.getState().refreshSession(),
  unauthorized: clearSession,
})

// Follow sign-in and sign-out made in other tabs.
window.addEventListener('storage', event => {
  if (event.key !== ACCESS && event.key !== REFRESH && event.key !== null) return
  const access = localStorage.getItem(ACCESS)
  useAuthStore.setState({ ...tokens(access, localStorage.getItem(REFRESH)), ...(access ? {} : { user: null }) })
  scheduleRefresh(access)
})

scheduleRefresh(localStorage.getItem(ACCESS))
