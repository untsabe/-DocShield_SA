import { History as HistoryIcon, ScanLine, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { VerdictBadge } from '../components/Verdict'
import { clearHistory, loadHistory } from '../lib/history'
import { docLabel } from '../lib/types'

export default function History() {
  const [items, setItems] = useState(loadHistory)

  return (
    <div className="container-page py-10 sm:py-14">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">My Scans</p>
          <h1 className="mt-3 text-3xl font-extrabold tracking-tight">Scan history</h1>
          <p className="mt-2 max-w-2xl text-sm text-ink-soft">
            A summary of recent scans, saved only in this browser. No images, names or ID numbers are kept.
          </p>
        </div>
        {items.length > 0 && (
          <button
            className="btn-secondary self-start"
            onClick={() => {
              clearHistory()
              setItems([])
            }}
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" /> Clear history
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <div className="card mt-8 flex flex-col items-center p-12 text-center">
          <HistoryIcon className="h-10 w-10 text-brand-200" aria-hidden="true" />
          <p className="mt-4 font-semibold">No scans yet</p>
          <p className="mt-1 text-sm text-ink-muted">Your scan summaries will appear here.</p>
          <Link to="/scan" className="btn-primary mt-6">
            <ScanLine className="h-4 w-4" aria-hidden="true" /> Scan a Document
          </Link>
        </div>
      ) : (
        <div className="card mt-8 overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-ink-muted">
              <tr>
                <th className="px-4 py-3 font-semibold">Document</th>
                <th className="px-4 py-3 font-semibold">Result</th>
                <th className="hidden px-4 py-3 font-semibold sm:table-cell">Issues</th>
                <th className="px-4 py-3 font-semibold">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((h) => (
                <tr key={h.scan_id}>
                  <td className="px-4 py-3 font-medium">{docLabel(h.document_type)}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <VerdictBadge verdict={h.verdict} />
                      <span className="hidden text-ink-muted md:inline">{h.headline}</span>
                    </div>
                  </td>
                  <td className="hidden px-4 py-3 sm:table-cell">{h.issues}</td>
                  <td className="px-4 py-3 text-ink-muted">
                    {new Date(h.processed_at).toLocaleDateString('en-ZA', { day: 'numeric', month: 'short', year: 'numeric' })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
