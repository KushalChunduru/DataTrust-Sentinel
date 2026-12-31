import type { ReactNode } from 'react'
import { Wifi, WifiOff } from 'lucide-react'

export function DataBadge({ live }: { live: boolean }) {
  return (
    <span className={`inline-flex items-center gap-2 text-xs px-3 py-1.5 rounded-full ${live ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-600'}`}>
      {live ? <Wifi size={14} aria-hidden="true" /> : <WifiOff size={14} aria-hidden="true" />}
      {live ? 'Live data' : 'Demo data'}
    </span>
  )
}

interface Props {
  title: ReactNode
  /** Omit for pages that have no API behind them. */
  live?: boolean
  loading?: boolean
  error?: string | null
  actions?: ReactNode
  notice?: string
  children?: ReactNode
}

/** Page heading with the data source badge and the loading and error states. */
export default function Page({ title, live, loading, error, actions, notice, children }: Props) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h1 className="text-xl font-semibold text-charcoal">{title}</h1>
        <div className="flex items-center gap-2">
          {live !== undefined && !loading && <DataBadge live={live} />}
          {actions}
        </div>
      </div>
      {notice && <p className="text-sm bg-yellow-50 border border-yellow-200 rounded-input px-3 py-2">{notice}</p>}
      {error && <p role="alert" className="text-sm text-error">{error}</p>}
      {loading ? <p className="text-sm text-medium-grey">Loading</p> : children}
    </div>
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`bg-white rounded-card shadow-sm border border-gray-100 ${className}`}>{children}</div>
}

export function Table({ head, children, empty }: { head: string[]; children: ReactNode[]; empty: string }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-light-grey border-b border-gray-200">
            {head.map(label => <th key={label} className="text-left px-4 py-3 font-medium text-dark-grey">{label}</th>)}
          </tr>
        </thead>
        <tbody>
          {children}
          {children.length === 0 && (
            <tr><td colSpan={head.length} className="px-4 py-8 text-center text-medium-grey">{empty}</td></tr>
          )}
        </tbody>
      </table>
    </Card>
  )
}
