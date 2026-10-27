import { Link } from 'react-router-dom'

export function ShieldMark({ className = 'h-9 w-9' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path d="M16 2 4 6.5v8.2C4 22.3 9.1 28 16 30c6.9-2 12-7.7 12-15.3V6.5L16 2Z" fill="#155EEF" />
      <path d="M16 5.2 7 8.6v6.1c0 5.8 3.8 10.3 9 12.1 5.2-1.8 9-6.3 9-12.1V8.6l-9-3.4Z" fill="#fff" />
      <path d="m11 16 3.6 3.6L21.5 12" fill="none" stroke="#16A34A" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5" aria-label="DocShield SA home">
      <ShieldMark />
      <span className="leading-tight">
        <span className="block text-lg font-extrabold tracking-tight text-ink">
          DocShield <span className="text-brand-600">SA</span>
        </span>
        {!compact && (
          <span className="hidden text-[11px] font-medium text-ink-muted sm:block">
            Safer Documents. Smarter Decisions.
          </span>
        )}
      </span>
    </Link>
  )
}
