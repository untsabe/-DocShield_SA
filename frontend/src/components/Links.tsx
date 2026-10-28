import { Link2, ShieldAlert, ShieldCheck, ShieldQuestion } from 'lucide-react'
import type { LinkCheck } from '../lib/types'

const STYLE = {
  dangerous: { row: 'bg-danger-50', badge: 'bg-danger-600 text-white', label: 'Dangerous', Icon: ShieldAlert, icon: 'text-danger-600' },
  suspicious: { row: 'bg-amber-50/60', badge: 'bg-amber-100 text-amber-700', label: 'Suspicious', Icon: ShieldQuestion, icon: 'text-amber-600' },
  low: { row: '', badge: 'bg-safe-50 text-safe-700', label: 'No issues found', Icon: ShieldCheck, icon: 'text-safe-600' },
}

const INTEL_STYLE: Record<string, string> = {
  malicious: 'bg-danger-600 text-white',
  suspicious: 'bg-amber-100 text-amber-700',
  clean: 'bg-safe-50 text-safe-700',
  unknown: 'bg-slate-100 text-ink-soft',
  error: 'bg-slate-100 text-ink-muted',
}

/** Shows a link address as plain text with dots defanged, so it can't be clicked or auto-linked. */
/** A link shown as plain, unclickable text with the dots broken (hxxps://evil[.]com). */
export function Address({ url }: { url: string }) {
  return <span className="break-all font-mono text-sm">{url.replace(/^http/i, 'hxxp').replace(/\./g, '[.]')}</span>
}

/** Numbers for links that have a position on a page (drawn as L1, L2… on the preview). */
export function linkNumbers(links: LinkCheck[]): number[] {
  let n = 0
  return links.map((l) => (l.bbox && l.risk !== 'low' ? ++n : 0))
}

export function LinksPanel({ links, intelStatus, title = 'Links in this document' }: { links: LinkCheck[]; intelStatus: string; title?: string }) {
  if (links.length === 0) return null
  const numbers = linkNumbers(links)
  const risky = links.filter((l) => l.risk !== 'low').length
  return (
    <section className="card mt-6 overflow-hidden" aria-labelledby="links-title">
      <div className="flex items-start gap-3 border-b border-slate-100 p-5">
        <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${risky ? 'bg-danger-600 text-white' : 'bg-brand-50 text-brand-600'}`}>
          <Link2 className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <h2 id="links-title" className="text-lg font-semibold">
            {title} ({links.length})
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            {risky
              ? `${risky} link${risky === 1 ? '' : 's'} need${risky === 1 ? 's' : ''} attention. Addresses are shown as text so they can't be clicked by accident.`
              : 'Every link was checked for phishing tricks. Addresses are shown as text so they can’t be clicked by accident.'}
          </p>
        </div>
      </div>
      <ul className="divide-y divide-slate-100">
        {links.map((l, i) => {
          const s = STYLE[l.risk]
          return (
            <li key={`${l.url}-${i}`} className={`px-5 py-4 ${s.row}`}>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <s.Icon className={`h-4 w-4 ${s.icon}`} aria-hidden="true" />
                <span className={`rounded-full px-2 py-0.5 font-semibold ${s.badge}`}>{s.label}</span>
                {numbers[i] > 0 && <span className="rounded bg-amber-500 px-1.5 font-bold leading-5 text-white">L{numbers[i]}</span>}
                <span className="text-ink-muted">{l.location}</span>
                {l.official_of && <span className="rounded-full bg-white px-2 py-0.5 text-safe-700 ring-1 ring-safe-100">Official {l.official_of} website</span>}
              </div>
              {l.shown_text && l.shown_text !== l.url && (
                <p className="mt-2 text-sm">
                  <span className="text-ink-muted">Shows: </span>
                  <span className="font-medium">{l.shown_text}</span>
                </p>
              )}
              <p className="mt-1">
                {l.shown_text && l.shown_text !== l.url && <span className="text-sm text-ink-muted">Really opens: </span>}
                <Address url={l.url} />
              </p>
              {l.reasons.length > 0 && (
                <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm text-ink-soft">
                  {l.reasons.map((r) => (
                    <li key={r}>{r.charAt(0).toUpperCase() + r.slice(1)}</li>
                  ))}
                </ul>
              )}
              {l.intel.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2 text-xs">
                  {l.intel.map((h) => (
                    <span key={h.provider} className={`rounded-full px-2 py-0.5 font-medium ${INTEL_STYLE[h.verdict]}`} title={h.detail}>
                      {h.provider}: {h.detail}
                    </span>
                  ))}
                </div>
              )}
            </li>
          )
        })}
      </ul>
      <p className="border-t border-slate-100 px-5 py-3 text-xs text-ink-muted">{intelStatus}</p>
    </section>
  )
}
