import { CircleCheck, CircleX, Info, Landmark, LoaderCircle, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { ApiError, verifyIdentity } from '../lib/api'
import type { IdentityCheckOffer, IdentityCheckResult } from '../lib/types'

const STYLE = {
  pass: { box: 'border-safe-100 bg-safe-50', text: 'text-safe-700', Icon: CircleCheck },
  warn: { box: 'border-amber-100 bg-amber-50', text: 'text-amber-700', Icon: TriangleAlert },
  fail: { box: 'border-danger-100 bg-danger-50', text: 'text-danger-700', Icon: CircleX },
  info: { box: 'border-slate-200 bg-paper-50', text: 'text-ink-soft', Icon: Info },
}

/** Optional Home Affairs alive/deceased check for a scanned SA ID. */
export function IdentityCheckPanel({ offer }: { offer: IdentityCheckOffer | null }) {
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<IdentityCheckResult | null>(null)
  if (!offer || offer.provider === 'off') return null

  async function run() {
    if (!offer?.ref) return
    setBusy(true)
    setError(null)
    try {
      setResult(await verifyIdentity(offer.ref, consent))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const style = result ? STYLE[result.severity] : null
  return (
    <section className="card mt-6 p-5 sm:p-6" aria-labelledby="identity-title">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-600">
          <Landmark className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="identity-title" className="text-lg font-semibold">Check with Home Affairs</h2>
            {offer.demo && (
              <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-bold tracking-wide text-amber-700">
                DEMO MODE
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-ink-soft">
            The document can be perfect and still belong to someone else, or to a person who has died. This checks the
            ID number against the population register.
          </p>
          {offer.demo && (
            <p className="mt-2 text-xs text-amber-700">
              Demo mode uses fictional test records only. No real Home Affairs data is checked until an authorised
              provider is connected.
            </p>
          )}
        </div>
      </div>

      {!offer.available ? (
        <p className="mt-4 rounded-xl bg-paper-50 p-3 text-sm text-ink-soft">{offer.reason}</p>
      ) : result && style ? (
        <div className={`mt-5 rounded-xl border p-4 ${style.box}`} role="status">
          <p className={`flex items-center gap-2 font-semibold ${style.text}`}>
            <style.Icon className="h-5 w-5 shrink-0" aria-hidden="true" /> {result.title}
          </p>
          <p className="mt-1 text-sm text-ink-soft">{result.detail}</p>
          {result.names_match === true && (
            <p className="mt-1 text-sm text-ink-soft">The surname on the register matches the document.</p>
          )}
          <p className="mt-3 text-xs text-ink-muted">
            Source: {result.provider} · {new Date(result.checked_at).toLocaleString('en-ZA')}
            {result.demo && ' · not a real Home Affairs response'}
          </p>
        </div>
      ) : (
        <div className="no-print mt-5">
          <label className="flex cursor-pointer gap-3 rounded-xl border border-slate-200 p-4 text-sm">
            <input
              id="identity-consent"
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-300 accent-brand-600"
            />
            <span className="text-ink-soft">
              I am authorised to verify this person’s identity, and consent to ID number {offer.masked_id} being
              checked{offer.demo ? ' (demo: checked against fictional test records only)' : ' with Home Affairs through our verification provider'}.
            </span>
          </label>
          <button type="button" onClick={run} disabled={!consent || busy} className="btn-primary mt-4">
            {busy ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Landmark className="h-4 w-4" aria-hidden="true" />}
            {busy ? 'Checking…' : 'Check with Home Affairs'}
          </button>
          {error && (
            <p className="mt-3 flex gap-2 rounded-xl border border-danger-100 bg-danger-50 p-3 text-sm text-danger-700" role="alert">
              <TriangleAlert className="h-4 w-4 shrink-0" aria-hidden="true" /> {error}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
