import { useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Loader2, ShieldCheck } from 'lucide-react'
import { ApiError } from '../../api/client'
import { useAuthStore } from '../../store/authStore'

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

interface Problem {
  message: string
  unreachable?: boolean
}

function describe(error: unknown): Problem {
  if (error instanceof ApiError) {
    if (error.status === 429) return { message: 'Too many attempts. Please wait a minute and try again.' }
    // Never say which of the two fields was wrong.
    if (error.status < 500) return { message: 'Invalid credentials' }
  }
  return { message: 'An error occurred. The server could not be reached.', unreachable: true }
}

export default function Login() {
  const { isAuthenticated, login, enterDemo } = useAuthStore()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/dashboard'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [problem, setProblem] = useState<Problem | null>(null)

  if (isAuthenticated && !submitting) return <Navigate to={from} replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!EMAIL.test(email)) return setProblem({ message: 'Enter a valid email address.' })
    if (password.length < 8) return setProblem({ message: 'Password must be at least 8 characters.' })
    setSubmitting(true)
    setProblem(null)
    try {
      await login(email, password)
      navigate(from, { replace: true })
    } catch (error) {
      setProblem(describe(error))
      setSubmitting(false)
    }
  }

  const field =
    'w-full px-3 py-2 text-sm border border-gray-300 rounded-input bg-white focus:outline-none focus:ring-2 focus:ring-fujitsu-red/30 focus:border-fujitsu-red'

  return (
    <main className="min-h-screen flex items-center justify-center bg-light-grey px-4">
      <div className="w-full max-w-sm bg-white rounded-card shadow-md p-8">
        <div className="flex flex-col items-center text-center mb-6">
          <ShieldCheck size={36} className="text-fujitsu-red mb-2" aria-hidden="true" />
          <h1 className="text-xl font-semibold text-charcoal">DataTrust Sentinel</h1>
          <p className="text-xs text-dark-grey mt-1">A Fujitsu partnership project with VIT Pune</p>
        </div>

        <form onSubmit={submit} noValidate className="space-y-4">
          <div>
            <label htmlFor="email" className="block text-sm font-medium mb-1">Email</label>
            <input id="email" type="email" autoComplete="username" autoFocus value={email}
              onChange={e => setEmail(e.target.value)} className={field} />
          </div>
          <div>
            <label htmlFor="password" className="block text-sm font-medium mb-1">Password</label>
            <input id="password" type="password" autoComplete="current-password" value={password}
              onChange={e => setPassword(e.target.value)} className={field} />
          </div>

          {problem && <p role="alert" className="text-sm text-error">{problem.message}</p>}

          <button type="submit" disabled={submitting}
            className="w-full flex items-center justify-center gap-2 py-2 text-sm font-medium text-white bg-fujitsu-red rounded-input hover:bg-fujitsu-red-hover disabled:opacity-60">
            {submitting && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
            {submitting ? 'Signing in' : 'Sign In'}
          </button>
        </form>

        {problem?.unreachable && (
          <button type="button" onClick={() => { enterDemo(); navigate(from, { replace: true }) }}
            className="w-full mt-3 py-2 text-sm border border-gray-300 rounded-input hover:bg-light-grey">
            Continue with demo data
          </button>
        )}
      </div>
    </main>
  )
}
