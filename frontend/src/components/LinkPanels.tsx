import { CloudDownload, ListChecks, ShieldCheck } from 'lucide-react'
import type { Finding, LinkCheckResult, LinkScanResult, LinkSource, Verdict } from '../lib/types'
import { Address, LinksPanel } from './Links'
import { StatusIcon, VerdictBadge, VerdictIcon, verdictPanelClass } from './Verdict'

function VerdictCard({ verdict, eyebrow, headline, summary }: { verdict: Verdict; eyebrow: string; headline: string; summary: string }) {
  const style = verdictPanelClass(verdict)
  return (
    <div className={`flex flex-col gap-4 rounded-2xl border p-5 sm:flex-row sm:items-center ${style.panel}`} aria-live="polite">
      <div className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-full ${style.icon}`}>
        <VerdictIcon verdict={verdict} className="h-7 w-7" />
      </div>
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">{eyebrow}</p>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <h2 className="text-2xl font-semibold tracking-tight">{headline}</h2>
          <VerdictBadge verdict={verdict} />
        </div>
        <p className="mt-1 text-sm text-ink-soft">{summary}</p>
      </div>
    </div>
  )
}

function FindingList({ findings }: { findings: Finding[] }) {
  const shown = findings.filter((f) => f.status !== 'pass')
  if (shown.length === 0) return null
  return (
    <ul className="mt-4 divide-y divide-slate-100 rounded-2xl border border-slate-200 bg-white">
      {shown.map((f) => (
        <li key={f.id} className="flex gap-3 px-4 py-3">
          <StatusIcon status={f.status} />
          <div>
            <p className="font-medium">{f.title}</p>
            <p className="text-sm text-ink-muted">{f.detail}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}

/** Stage 1 result: the address checked without opening it. */
export function LinkCheckPanel({ check }: { check: LinkCheckResult }) {
  return (
    <section className="mt-6" aria-label="Link check result">
      <VerdictCard verdict={check.verdict} eyebrow="Step 1 · Link checked without opening it" headline={check.headline} summary={check.summary} />
      <div className="mt-4 rounded-2xl border border-slate-200 bg-white px-4 py-3">
        <p className="text-xs text-ink-muted">Checked address{check.service ? ` · ${check.service}` : ''}</p>
        <p className="mt-1">
          <Address url={check.url} />
        </p>
        {check.link.reasons.length > 0 && (
          <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm text-ink-soft">
            {check.link.reasons.map((r) => (
              <li key={r}>{r.charAt(0).toUpperCase() + r.slice(1)}</li>
            ))}
          </ul>
        )}
      </div>
      <FindingList findings={check.findings.filter((f) => !f.id.startsWith('link_dangerous') && !f.id.startsWith('link_suspicious'))} />
      <p className={`mt-4 flex gap-2 rounded-xl p-4 text-sm ${check.can_fetch ? 'bg-brand-50 text-ink-soft' : 'bg-danger-50 text-danger-700'}`}>
        {check.can_fetch ? <ShieldCheck className="h-5 w-5 shrink-0 text-brand-600" aria-hidden="true" /> : <VerdictIcon verdict="RED" className="h-5 w-5 shrink-0" />}
        {check.fetch_note}
      </p>
    </section>
  )
}

/** Stage 2 result when the link didn't give back a scannable document. */
export function LinkScanPanel({ result }: { result: LinkScanResult }) {
  return (
    <section className="mt-6" aria-label="Link scan result">
      <VerdictCard verdict={result.verdict} eyebrow="Step 2 · Downloaded on our server, never on your computer" headline={result.headline} summary={result.summary} />
      <FindingList findings={result.findings} />
      {result.steps.length > 0 && (
        <div className="mt-4 rounded-2xl border border-brand-100 bg-brand-50 p-4">
          <p className="flex items-center gap-2 text-sm font-semibold text-brand-600">
            <ListChecks className="h-4 w-4" aria-hidden="true" /> What to do
          </p>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-ink-soft">
            {result.steps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
        </div>
      )}
      <LinksPanel links={result.links} intelStatus="Each step of the link was checked; addresses are shown as text so they can’t be clicked." title="Where the link went" />
    </section>
  )
}

/** On the results page: where a document came from when it was scanned from a link. */
export function LinkSourceBanner({ source }: { source: LinkSource }) {
  const moved = source.final_url !== source.url
  return (
    <section className="mt-4 flex gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-3 text-sm">
      <CloudDownload className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
      <div className="min-w-0">
        <p>
          <span className="font-medium">Scanned from a link</span>
          {source.service && <span className="text-ink-muted"> · {source.service}</span>}
          {source.filename && <span className="text-ink-muted"> · {source.filename}</span>}
          <span className="text-ink-muted"> · downloaded on our server, never opened on your computer</span>
        </p>
        <p className="mt-1">
          <Address url={source.url} />
        </p>
        {moved && (
          <p className="mt-1 text-ink-muted">
            Downloaded from{source.redirects.length > 0 ? ` (after ${source.redirects.length} redirect${source.redirects.length === 1 ? '' : 's'})` : ''}:{' '}
            <Address url={source.final_url} />
          </p>
        )}
      </div>
    </section>
  )
}
