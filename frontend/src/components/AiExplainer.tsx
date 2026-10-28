import { LoaderCircle, ShieldCheck, Sparkles, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ApiError, explainResult, getHealth, MAX_QUESTION_LENGTH } from '../lib/api'
import type { AnalysisResult, Explanation } from '../lib/types'

// Plain-language explanation of a result. Free built-in mode by default; uses
// Claude when configured (it only sees DocShield's findings, numbers removed).
// Neither mode can change the result.
export function AiExplainer({ result }: { result: AnalysisResult }) {
  const [available, setAvailable] = useState(false)
  const [mode, setMode] = useState<'claude' | 'built-in'>('built-in')
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [explanation, setExplanation] = useState<Explanation | null>(null)

  useEffect(() => {
    let active = true
    getHealth().then((h) => {
      if (!active) return
      setAvailable(!!h?.ai_explainer_available)
      setMode(h?.ai_mode ?? 'built-in')
    })
    return () => {
      active = false
    }
  }, [])

  if (!available) return null

  async function ask() {
    setBusy(true)
    setError(null)
    try {
      setExplanation(await explainResult(result, question))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card mt-6 p-5 sm:p-6" aria-labelledby="ai-explainer-title">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-600">
          <Sparkles className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <h2 id="ai-explainer-title" className="text-lg font-semibold">Explain this result</h2>
          <p className="mt-1 text-sm text-ink-soft">
            {mode === 'claude'
              ? 'Get a plain-language explanation from AI and ask a question about this result. The AI explains the result but can’t change it.'
              : 'Get a plain-language explanation of what each finding means and what to do next.'}
          </p>
          <p className="mt-2 flex items-start gap-1.5 text-xs text-ink-muted">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-safe-600" aria-hidden="true" />
            {mode === 'claude'
              ? 'Only the findings list is sent to Anthropic’s Claude, with all numbers removed. The image and the text on the document are never sent.'
              : 'Generated on our server from DocShield’s own rules. Nothing is sent to any outside service.'}
          </p>
        </div>
      </div>

      {explanation ? (
        <div className="mt-5 space-y-4 rounded-xl bg-paper-50 p-4 text-sm sm:p-5">
          <p className="text-base leading-relaxed text-ink">{explanation.summary}</p>
          {explanation.key_points.length > 0 && (
            <div>
              <h3 className="font-semibold">What the findings mean</h3>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-ink-soft">
                {explanation.key_points.map((p) => <li key={p}>{p}</li>)}
              </ul>
            </div>
          )}
          {explanation.next_steps.length > 0 && (
            <div>
              <h3 className="font-semibold">Suggested next steps</h3>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-ink-soft">
                {explanation.next_steps.map((p) => <li key={p}>{p}</li>)}
              </ul>
            </div>
          )}
          {explanation.answer && (
            <div>
              <h3 className="font-semibold">{explanation.source === 'claude' ? 'Your question' : 'About your question'}</h3>
              <p className="mt-1 text-ink-soft">{explanation.answer}</p>
            </div>
          )}
          <p className="border-t border-slate-200 pt-3 text-xs text-ink-muted">{explanation.disclaimer}</p>
          {mode === 'claude' && (
            <button type="button" className="no-print text-sm font-medium text-brand-600 hover:underline" onClick={() => setExplanation(null)}>
              Ask another question
            </button>
          )}
        </div>
      ) : (
        <div className="no-print mt-5">
          {mode === 'claude' && (<>
          <label htmlFor="ai-question" className="text-sm font-medium">
            Your question <span className="font-normal text-ink-muted">(optional)</span>
          </label>
          <textarea
            id="ai-question"
            value={question}
            onChange={(e) => setQuestion(e.target.value.slice(0, MAX_QUESTION_LENGTH))}
            rows={2}
            placeholder="e.g. What should I ask for before accepting this document?"
            className="mt-1.5 w-full rounded-xl border border-slate-200 p-3 text-sm focus:border-brand-600 focus:outline-none"
          />
          </>)}
          <div className="mt-1 flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
            <button type="button" onClick={ask} disabled={busy} className="btn-primary">
              {busy ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Sparkles className="h-4 w-4" aria-hidden="true" />}
              {busy ? 'Explaining…' : 'Explain this result'}
            </button>
            {mode === 'claude' && <span className="text-right text-xs text-ink-muted">{question.length}/{MAX_QUESTION_LENGTH}</span>}
          </div>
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
