import { LoaderCircle, RefreshCw, Sparkles, TriangleAlert, UserRound } from 'lucide-react'
import { useState } from 'react'
import { analyseDocument, ApiError, scanLink } from '../lib/api'
import { saveToHistory } from '../lib/history'
import { useScan } from '../lib/scanContext'
import type { AnalysisResult, DocumentType } from '../lib/types'
import { TypePicker } from './TypePicker'

/** Shows how the document type was decided, and lets the user re-check the same file as another type. */
export function DetectedType({ result }: { result: AnalysisResult }) {
  const { file, setScan } = useScan()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { detection } = result

  async function change(t: DocumentType) {
    const link = result.source?.url
    if (!file && !link) return
    setBusy(true)
    setError(null)
    try {
      // Consent was given for this file on the scan page; re-checking it as another type is the same purpose.
      // A document scanned from a link is downloaded again on the server; it never reaches the browser.
      let r: AnalysisResult
      if (file) {
        r = await analyseDocument(file, t, true)
      } else {
        const scanned = await scanLink(link!, t, true)
        if (!scanned.document) throw new ApiError('The link no longer gives back the same document.')
        r = scanned.document
      }
      setScan(r, file)
      saveToHistory(r)
      setOpen(false)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="no-print mt-4 rounded-2xl border border-slate-200 bg-white px-5 py-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <p className="flex items-center gap-2 text-sm">
          {detection.auto ? (
            <Sparkles className="h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
          ) : (
            <UserRound className="h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
          )}
          <span>
            {detection.auto ? 'Recognised automatically as ' : 'Checked as '}
            <span className="font-semibold">{result.document_label}</span>
            {!detection.auto && ' (chosen by you)'}
          </span>
        </p>
        {file && (
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            className="flex items-center gap-1.5 self-start text-sm font-medium text-brand-600 hover:underline sm:self-auto"
            aria-expanded={open}
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" /> {open ? 'Keep this type' : 'Not right? Change type'}
          </button>
        )}
      </div>
      {open && (
        <div className="mt-4 border-t border-slate-100 pt-4">
          <p className="mb-3 text-sm text-ink-muted">
            Choose what this document really is. The same file is checked again; you don’t need to upload it again.
          </p>
          <TypePicker suggestions={detection.suggestions} current={result.document_type} disabled={busy} onPick={change} />
          {busy && (
            <p className="mt-3 flex items-center gap-2 text-sm text-ink-muted" role="status">
              <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> Checking again…
            </p>
          )}
          {error && (
            <p className="mt-3 flex items-center gap-2 text-sm text-danger-700" role="alert">
              <TriangleAlert className="h-4 w-4" aria-hidden="true" /> {error}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
