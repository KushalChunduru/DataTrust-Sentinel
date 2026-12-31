import { useCallback, useEffect, useState } from 'react'
import { ApiError } from './client'
import { useAuthStore } from '../store/authStore'

export interface LiveData<T> {
  data: T | null
  /** False when the bundled sample data is shown instead. */
  live: boolean
  loading: boolean
  error: string | null
  reload: () => void
}

export function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 403) return 'Your role does not have access to this data.'
    if (error.status === 429) return 'Too many requests. Please wait a minute and reload.'
  }
  return 'An error occurred while loading data.'
}

/**
 * Loads from the API. The sample is used only in demo mode or when the server cannot be
 * reached, never because the API returned nothing.
 */
export function useLive<T>(load: () => Promise<T>, sample: T, key = ''): LiveData<T> {
  const isDemo = useAuthStore(state => state.isDemo)
  const [state, setState] = useState<Omit<LiveData<T>, 'reload'>>({ data: null, live: true, loading: true, error: null })
  const [version, setVersion] = useState(0)
  const reload = useCallback(() => setVersion(v => v + 1), [])

  useEffect(() => {
    let cancelled = false
    if (isDemo) {
      setState({ data: sample, live: false, loading: false, error: null })
      return
    }
    setState(previous => ({ ...previous, loading: true, error: null }))
    load()
      .then(data => {
        if (!cancelled) setState({ data, live: true, loading: false, error: null })
      })
      .catch((error: unknown) => {
        if (cancelled) return
        const unreachable = !(error instanceof ApiError) || error.status >= 500
        setState(unreachable
          ? { data: sample, live: false, loading: false, error: null }
          : { data: null, live: true, loading: false, error: errorText(error) })
      })
    return () => { cancelled = true }
    // load and sample are recreated on every render; key says when to load again.
  }, [isDemo, key, version])

  return { ...state, reload }
}
