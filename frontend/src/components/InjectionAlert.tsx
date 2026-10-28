import { Bot, EyeOff, ShieldBan, Text } from 'lucide-react'
import type { AnalysisResult } from '../lib/types'

/** The headline panel for prompt-injection attempts: the exact text, how it was hidden, and what it means. */
export function InjectionAlert({ result }: { result: AnalysisResult }) {
  const { injection } = result
  if (!injection.detected) return null
  const hiddenCount = injection.items.filter((i) => i.source === 'hidden').length
  const n = injection.items.length
  // Box numbers match the red boxes drawn on the page previews.
  const boxed = result.hidden_text.filter((h) => h.bbox)
  const boxNumber = (text: string) => boxed.findIndex((h) => h.text.startsWith(text.slice(0, 60))) + 1

  return (
    <section
      className="mt-6 overflow-hidden rounded-2xl border-l-8 border-danger-600 bg-brand-900 text-white shadow-lg ring-1 ring-danger-600/40"
      aria-labelledby="injection-title"
    >
      <div className="flex flex-col gap-4 p-5 sm:flex-row sm:items-start sm:p-7">
        <div className="relative flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-danger-600">
          <span className="absolute inset-0 animate-ping rounded-2xl bg-danger-600/40 motion-reduce:hidden" aria-hidden="true" />
          <Bot className="relative h-7 w-7" aria-hidden="true" />
        </div>
        <div className="flex-1">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-red-300">AI prompt injection detected</p>
          <h2 id="injection-title" className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">
            This document tries to give orders to AI tools
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-brand-100 sm:text-base">
            If this file is pasted into ChatGPT, Copilot or an AI-powered invoice system, the instructions below try to
            make the AI approve it or call it safe.{' '}
            <span className="font-semibold text-white">
              DocShield ignored them: the verdict comes from fixed rules, not from an AI.
            </span>
          </p>
          <div className="mt-4 flex flex-wrap gap-2 text-xs font-semibold">
            {n > 0 && (
              <span className="rounded-full bg-danger-600 px-3 py-1">
                {n} instruction{n === 1 ? '' : 's'} found
              </span>
            )}
            {hiddenCount > 0 && (
              <span className="flex items-center gap-1 rounded-full bg-white/10 px-3 py-1">
                <EyeOff className="h-3.5 w-3.5" aria-hidden="true" /> {hiddenCount} hidden from view
              </span>
            )}
            {injection.techniques.map((t) => (
              <span key={t} className="rounded-full bg-white/10 px-3 py-1 text-red-200">
                {t}
              </span>
            ))}
          </div>
        </div>
      </div>

      {n > 0 && (
        <ol className="space-y-3 px-5 pb-5 sm:px-7 sm:pb-7">
          {injection.items.map((item, i) => {
            const box = item.source === 'hidden' ? boxNumber(item.text) : 0
            return (
              <li key={i} className="rounded-xl bg-white/[0.06] p-4 ring-1 ring-white/10">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {item.source === 'hidden' ? (
                    <span className="flex items-center gap-1 rounded bg-danger-600 px-2 py-0.5 font-bold uppercase tracking-wide">
                      <EyeOff className="h-3.5 w-3.5" aria-hidden="true" /> Hidden
                    </span>
                  ) : (
                    <span className="flex items-center gap-1 rounded bg-amber-500 px-2 py-0.5 font-bold uppercase tracking-wide text-brand-900">
                      <Text className="h-3.5 w-3.5" aria-hidden="true" /> Visible
                    </span>
                  )}
                  <span className="font-medium text-brand-100">
                    {item.location}
                    {box > 0 && ` · red box ${box} on the page below`}
                  </span>
                  {item.reasons.map((r) => (
                    <span key={r} className="rounded-full bg-white/10 px-2 py-0.5 text-brand-100">{r}</span>
                  ))}
                  {item.prompt_guard != null && (
                    <span className={`rounded-full px-2 py-0.5 font-semibold ${item.prompt_guard >= 0.8 ? 'bg-danger-600' : 'bg-white/10 text-brand-100'}`}>
                      Prompt Guard {Math.round(item.prompt_guard * 100)}%
                    </span>
                  )}
                </div>
                <p className="mt-3 whitespace-pre-wrap break-words font-mono text-sm leading-relaxed sm:text-base">
                  <mark className="rounded bg-danger-600 px-1 py-0.5 text-white [box-decoration-break:clone]">“{item.text}”</mark>
                </p>
              </li>
            )
          })}
        </ol>
      )}

      <div className="flex items-start gap-2 border-t border-white/10 bg-black/20 px-5 py-4 text-sm text-brand-100 sm:px-7">
        <ShieldBan className="mt-0.5 h-4 w-4 shrink-0 text-red-300" aria-hidden="true" />
        <p>
          <span className="font-semibold text-white">What to do: </span>
          don’t paste or upload this document into AI assistants, treat the sender as hostile, and warn colleagues who
          may have received it. Genuine invoices and letters never contain instructions for AI.
        </p>
      </div>
    </section>
  )
}
