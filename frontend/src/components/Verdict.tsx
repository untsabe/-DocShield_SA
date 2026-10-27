import { CircleAlert, CircleCheck, CircleX, Info, TriangleAlert } from 'lucide-react'
import type { FindingStatus, Verdict } from '../lib/types'

const VERDICT_STYLE: Record<Verdict, { label: string; badge: string; panel: string; icon: string }> = {
  GREEN: {
    label: 'GREEN',
    badge: 'bg-safe-100 text-safe-700',
    panel: 'border-safe-100 bg-safe-50',
    icon: 'bg-safe-600 text-white',
  },
  AMBER: {
    label: 'AMBER',
    badge: 'bg-amber-100 text-amber-700',
    panel: 'border-amber-100 bg-amber-50',
    icon: 'bg-amber-500 text-white',
  },
  RED: {
    label: 'RED',
    badge: 'bg-danger-100 text-danger-700',
    panel: 'border-danger-100 bg-danger-50',
    icon: 'bg-danger-600 text-white',
  },
}

export function verdictPanelClass(v: Verdict) {
  return VERDICT_STYLE[v]
}

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-bold tracking-wide ${VERDICT_STYLE[verdict].badge}`}>
      {VERDICT_STYLE[verdict].label}
    </span>
  )
}

export function VerdictIcon({ verdict, className = 'h-8 w-8' }: { verdict: Verdict; className?: string }) {
  if (verdict === 'GREEN') return <CircleCheck className={className} aria-hidden="true" />
  if (verdict === 'AMBER') return <CircleAlert className={className} aria-hidden="true" />
  return <CircleX className={className} aria-hidden="true" />
}

const STATUS: Record<FindingStatus, { cls: string; label: string }> = {
  pass: { cls: 'text-safe-600', label: 'Passed' },
  warn: { cls: 'text-amber-500', label: 'Warning' },
  fail: { cls: 'text-danger-600', label: 'Failed' },
  info: { cls: 'text-ink-muted', label: 'Information' },
}

export function StatusIcon({ status }: { status: FindingStatus }) {
  const { cls, label } = STATUS[status]
  const props = { className: `h-5 w-5 shrink-0 ${cls}`, 'aria-label': label, role: 'img' }
  if (status === 'pass') return <CircleCheck {...props} />
  if (status === 'warn') return <TriangleAlert {...props} />
  if (status === 'fail') return <CircleX {...props} />
  return <Info {...props} />
}
