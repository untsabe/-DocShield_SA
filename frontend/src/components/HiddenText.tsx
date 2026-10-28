import { EyeOff, ScanSearch } from 'lucide-react'
import type { HiddenText } from '../lib/types'

export interface LinkBox {
  bbox: number[]
  label: string
  title: string
}

/** An image with red boxes over hidden text and amber boxes over risky links (boxes are page fractions). */
export function HighlightedImage({ src, alt, items, linkBoxes = [] }: { src: string; alt: string; items: HiddenText[]; linkBoxes?: LinkBox[] }) {
  const boxes = items.filter((h) => h.bbox)
  return (
    <div className="relative">
      <img src={src} alt={alt} className="block h-auto w-full" />
      {linkBoxes.map((b) => {
        const [x0, y0, x1, y1] = b.bbox
        return (
          <div
            key={b.label}
            className="absolute rounded-sm border-2 border-amber-500 bg-amber-400/20 shadow-[0_0_0_3px_rgba(245,158,11,0.3)]"
            style={{ left: `${x0 * 100}%`, top: `${y0 * 100}%`, width: `${Math.max(x1 - x0, 0.01) * 100}%`, height: `${Math.max(y1 - y0, 0.008) * 100}%` }}
            title={b.title}
          >
            <span className="absolute -top-5 left-0 rounded bg-amber-500 px-1.5 text-[10px] font-bold leading-4 text-white">{b.label}</span>
          </div>
        )
      })}
      {boxes.map((h, i) => {
        const [x0, y0, x1, y1] = h.bbox as number[]
        return (
          <div
            key={i}
            className="absolute rounded-sm border-2 border-danger-600 bg-danger-600/20 shadow-[0_0_0_3px_rgba(217,45,32,0.25)]"
            style={{
              left: `${x0 * 100}%`,
              top: `${y0 * 100}%`,
              width: `${Math.max(x1 - x0, 0.01) * 100}%`,
              height: `${Math.max(y1 - y0, 0.008) * 100}%`,
            }}
            title={h.text}
          >
            <span className="absolute -top-5 left-0 rounded bg-danger-600 px-1.5 text-[10px] font-bold leading-4 text-white">
              {i + 1}
            </span>
          </div>
        )
      })}
    </div>
  )
}

function Score({ value }: { value: number }) {
  const pct = Math.round(value * 100)
  const cls = value >= 0.8 ? 'bg-danger-600 text-white' : value >= 0.5 ? 'bg-amber-100 text-amber-700' : 'bg-slate-100 text-ink-soft'
  return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>Prompt Guard: {pct}% injection</span>
}

/** Reveals every hidden passage, with where it was and why it was flagged. */
export function HiddenTextPanel({ items, promptGuardStatus }: { items: HiddenText[]; promptGuardStatus: string }) {
  if (items.length === 0) return null
  const hostile = items.some((h) => h.matches_injection_rules || (h.injection_score ?? 0) >= 0.8)
  // Number items that have a highlight box, matching the numbers drawn on the page.
  const numbers = items.reduce<number[]>((acc, h) => {
    acc.push(h.bbox ? (acc.filter((n) => n > 0).length + 1) : 0)
    return acc
  }, [])
  return (
    <section className="mt-6 overflow-hidden rounded-2xl border-2 border-danger-600/40 bg-danger-50" aria-labelledby="hidden-title">
      <div className="flex items-start gap-3 border-b border-danger-100 p-5 sm:p-6">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-danger-600 text-white">
          <EyeOff className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <h2 id="hidden-title" className="text-lg font-semibold text-danger-700">
            {hostile ? 'Hidden instructions found' : 'Hidden text found'}
          </h2>
          <p className="mt-1 text-sm text-ink-soft">
            This text is in the file but can’t be seen when the document is viewed or printed normally. It’s revealed
            here so you can see exactly what was hidden. It had no influence on the checks.
          </p>
        </div>
      </div>
      <ol className="divide-y divide-danger-100">
        {items.map((h, i) => {
          return (
            <li key={i} className="p-5 sm:p-6">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                {numbers[i] > 0 && (
                  <span className="rounded bg-danger-600 px-1.5 font-bold leading-5 text-white">{numbers[i]}</span>
                )}
                <span className="font-semibold text-ink">{h.location}</span>
                {h.reasons.map((r) => (
                  <span key={r} className="rounded-full bg-white px-2 py-0.5 font-medium text-danger-700 ring-1 ring-danger-100">{r}</span>
                ))}
                {h.matches_injection_rules && (
                  <span className="rounded-full bg-danger-600 px-2 py-0.5 font-semibold text-white">Matches injection rules</span>
                )}
                {h.injection_score != null && <Score value={h.injection_score} />}
              </div>
              <p className="mt-3 whitespace-pre-wrap break-words rounded-xl bg-white p-3 font-mono text-sm leading-relaxed text-ink shadow-sm">
                {h.before && <span className="text-ink-muted">…{h.before} </span>}
                <mark className="rounded bg-danger-600 px-1 text-white">{h.text}</mark>
                {h.after && <span className="text-ink-muted"> {h.after}…</span>}
              </p>
            </li>
          )
        })}
      </ol>
      <p className="flex items-center gap-1.5 border-t border-danger-100 px-5 py-3 text-xs text-ink-muted sm:px-6">
        <ScanSearch className="h-3.5 w-3.5" aria-hidden="true" />
        Prompt Guard 2 (Built with Llama): {promptGuardStatus}
      </p>
    </section>
  )
}
