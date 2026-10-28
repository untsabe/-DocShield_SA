import { ArrowLeft, Bot, Download, Info, MessageSquareText, RotateCcw, ZoomIn, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { AiExplainer } from '../components/AiExplainer'
import { DetectedType } from '../components/DetectedType'
import { InjectionAlert } from '../components/InjectionAlert'
import { HiddenTextPanel, HighlightedImage, type LinkBox } from '../components/HiddenText'
import { LinkSourceBanner } from '../components/LinkPanels'
import { linkNumbers, LinksPanel } from '../components/Links'
import { IdentityCheckPanel } from '../components/IdentityCheck'
import { StatusIcon, VerdictBadge, VerdictIcon, verdictPanelClass } from '../components/Verdict'
import { useScan } from '../lib/scanContext'

function Lightbox({ src, alt, onClose }: { src: string; alt: string; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/80 p-4" role="dialog" aria-modal="true" aria-label={alt} onClick={onClose}>
      <button className="absolute right-4 top-4 rounded-full bg-white p-2" aria-label="Close" onClick={onClose}>
        <X className="h-5 w-5" />
      </button>
      <img src={src} alt={alt} className="max-h-full max-w-full rounded-lg" onClick={(e) => e.stopPropagation()} />
    </div>
  )
}

function ImagePanel({ title, src, alt, caption }: { title: string; src: string | null; alt: string; caption?: string }) {
  const [zoom, setZoom] = useState(false)
  const [broken, setBroken] = useState(false)
  return (
    <figure className="card overflow-hidden">
      <figcaption className="flex items-center justify-between border-b border-slate-100 px-4 py-3 text-sm font-semibold">
        {title}
        {src && !broken && (
          <button onClick={() => setZoom(true)} className="no-print rounded-lg p-1.5 text-ink-muted hover:bg-slate-100" aria-label={`Enlarge ${title}`}>
            <ZoomIn className="h-4 w-4" />
          </button>
        )}
      </figcaption>
      <div className="flex aspect-[4/3] items-center justify-center bg-slate-900/95 p-2">
        {src && !broken ? (
          <img src={src} alt={alt} className="max-h-full max-w-full object-contain" onError={() => setBroken(true)} />
        ) : (
          <p className="px-6 text-center text-sm text-slate-300">Preview not available for this file type in your browser.</p>
        )}
      </div>
      {caption && <p className="px-4 py-3 text-xs text-ink-muted">{caption}</p>}
      {zoom && src && <Lightbox src={src} alt={alt} onClose={() => setZoom(false)} />}
    </figure>
  )
}

export default function Results() {
  const { result, imageUrl, clearScan } = useScan()
  const navigate = useNavigate()
  if (!result) return <Navigate to="/scan" replace />

  const style = verdictPanelClass(result.verdict)
  const issues = result.findings.filter((f) => f.status === 'warn' || f.status === 'fail').length
  const pg = result.prompt_guard
  const promptGuardLabel = pg.available
    ? `${pg.segments_scored} segments scored, highest ${Math.round((pg.max_score ?? 0) * 100)}%`
    : pg.status
  const numbers = linkNumbers(result.links)
  const linkBoxes = (page: number | null): LinkBox[] =>
    result.links.flatMap((l, i) =>
      numbers[i] > 0 && l.bbox && l.page === page ? [{ bbox: l.bbox, label: `L${numbers[i]}`, title: l.url }] : [],
    )
  const startNew = () => {
    clearScan()
    navigate('/scan')
  }

  return (
    <div className="container-page py-8 sm:py-10">
      <div className="no-print flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <button onClick={startNew} className="flex items-center gap-1.5 self-start text-sm font-medium text-brand-600 hover:underline">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to scan
        </button>
        <div className="flex gap-2">
          <button onClick={() => window.print()} className="btn-secondary flex-1 sm:flex-none">
            <Download className="h-4 w-4" aria-hidden="true" /> Download report
          </button>
          <button onClick={startNew} className="btn-primary flex-1 sm:flex-none">
            <RotateCcw className="h-4 w-4" aria-hidden="true" /> Start New Scan
          </button>
        </div>
      </div>

      {/* Verdict */}
      <section className={`mt-6 rounded-2xl border p-5 sm:p-8 ${style.panel}`} aria-live="polite">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
          <div className={`flex h-16 w-16 shrink-0 items-center justify-center rounded-full ${style.icon}`}>
            <VerdictIcon verdict={result.verdict} />
          </div>
          <div className="flex-1">
            <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
              Document Risk Assessment · {result.document_label}
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-3">
              <h1 className="text-3xl font-semibold tracking-tight">{result.headline}</h1>
              <VerdictBadge verdict={result.verdict} />
              {result.injection.detected && (
                <span className="flex items-center gap-1 rounded-full bg-brand-900 px-2.5 py-1 text-xs font-bold uppercase tracking-wide text-white">
                  <Bot className="h-3.5 w-3.5 text-red-300" aria-hidden="true" /> Prompt injection
                </span>
              )}
            </div>
            <p className="mt-2 max-w-3xl text-ink-soft">{result.summary}</p>
          </div>
          <dl className="grid grid-cols-2 gap-4 rounded-xl bg-white/70 p-4 text-center sm:w-56">
            <div>
              <dt className="text-xs text-ink-muted">Risk score</dt>
              <dd className="text-2xl font-bold">{result.risk_score}<span className="text-sm text-ink-muted">/100</span></dd>
            </div>
            <div>
              <dt className="text-xs text-ink-muted">Issues</dt>
              <dd className="text-2xl font-bold">{issues}</dd>
            </div>
          </dl>
        </div>
      </section>

      <InjectionAlert result={result} />

      {result.source && <LinkSourceBanner source={result.source} />}

      <DetectedType result={result} />

      {/* Hidden instructions are already shown above; this panel lists the rest (e.g. harmless hidden notes). */}
      <HiddenTextPanel
        items={result.injection.items.length > 0 && result.hidden_text.every((h) => h.matches_injection_rules || (h.injection_score ?? 0) >= 0.8) ? [] : result.hidden_text}
        promptGuardStatus={promptGuardLabel}
      />

      <LinksPanel links={result.links} intelStatus={result.threat_intel.status} />

      {/* Images */}
      {result.file_type === 'image' && (
        <section className="mt-6 grid gap-6 md:grid-cols-2">
          {imageUrl && result.hidden_text.some((h) => h.bbox) ? (
            <figure className="card overflow-hidden">
              <figcaption className="border-b border-slate-100 px-4 py-3 text-sm font-semibold">
                Original image: hidden text highlighted
              </figcaption>
              <HighlightedImage src={imageUrl} alt="Uploaded document with hidden text highlighted" items={result.hidden_text} />
            </figure>
          ) : (
            <ImagePanel title="Original image" src={imageUrl} alt="Uploaded document" />
          )}
          <ImagePanel
            title="Error level analysis (ELA)"
            src={result.ela.image}
            alt="Error level analysis of the document"
            caption={result.ela.note}
          />
        </section>
      )}
      {result.pages.length > 0 && (
        <section className="mt-6 grid gap-6 md:grid-cols-2">
          {result.pages.map((p) => {
            const items = result.hidden_text.filter((h) => h.page === p.page)
            const boxes = linkBoxes(p.page)
            const marked = [items.some((h) => h.bbox) && 'hidden text', boxes.length > 0 && 'risky links'].filter(Boolean)
            return (
              <figure key={p.page} className="card overflow-hidden">
                <figcaption className="border-b border-slate-100 px-4 py-3 text-sm font-semibold">
                  Page {p.page}{marked.length ? `: ${marked.join(' and ')} highlighted` : ''}
                </figcaption>
                <HighlightedImage src={p.image} alt={`Page ${p.page} of the document`} items={items} linkBoxes={boxes} />
              </figure>
            )
          })}
        </section>
      )}

      {/* Findings */}
      <section className="card mt-6">
        <h2 className="border-b border-slate-100 px-5 py-4 text-lg font-semibold">Findings</h2>
        <ul className="divide-y divide-slate-100">
          {result.findings.map((f) => (
            <li key={f.id} className="grid gap-1 px-5 py-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] sm:gap-6">
              <div className="flex items-start gap-3">
                <StatusIcon status={f.status} />
                <span className="font-medium">{f.title}</span>
              </div>
              <p className="pl-8 text-sm text-ink-muted sm:pl-0">{f.detail}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* Recommendation */}
      <section className="mt-6 flex gap-4 rounded-2xl border border-brand-100 bg-brand-50 p-5 sm:p-6">
        <div className="hidden h-12 w-12 shrink-0 items-center justify-center rounded-full bg-white text-brand-600 sm:flex">
          <MessageSquareText className="h-6 w-6" aria-hidden="true" />
        </div>
        <div>
          <p className="text-sm font-semibold text-brand-600">Our recommendation</p>
          <h2 className="mt-1 text-lg font-semibold">{result.recommendation.title}</h2>
          <p className="mt-1 text-ink-soft">{result.recommendation.text}</p>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-ink-soft">
            {result.recommendation.steps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </div>
      </section>

      <IdentityCheckPanel offer={result.identity_check ?? null} />

      <AiExplainer result={result} />

      {/* Technical details */}
      <details className="card mt-6 px-5 py-4 text-sm">
        <summary className="cursor-pointer font-semibold">Technical details</summary>
        <dl className="mt-4 grid gap-x-8 gap-y-2 sm:grid-cols-2">
          {[
            ['Scan reference', result.scan_id],
            ['Processed', new Date(result.processed_at).toLocaleString('en-ZA')],
            ['File type', { image: 'Photo / scan', pdf: 'PDF', docx: 'Word document' }[result.file_type]],
            ['Image size', result.quality ? `${result.quality.width} × ${result.quality.height}px` : '—'],
            ['Sharpness', result.quality ? result.quality.sharpness.toFixed(0) : '—'],
            ['Text source', result.ocr.available ? `${result.ocr.engine}` : 'Not available'],
            ['OCR confidence', result.ocr.confidence != null ? `${result.ocr.confidence.toFixed(0)}%` : '—'],
            ['ELA level', result.ela.level.replace('_', ' ')],
            ['ELA anomaly ratio', result.ela.anomaly_ratio?.toFixed(2) ?? '—'],
            ['Hidden text items', String(result.hidden_text.length)],
            ['Links checked', String(result.links.length)],
            ['Threat intelligence', result.threat_intel.providers.length ? result.threat_intel.providers.join(', ') : 'Offline checks only'],
            ['Prompt Guard', promptGuardLabel],
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between gap-4 border-b border-slate-100 py-1.5">
              <dt className="text-ink-muted">{k}</dt>
              <dd className="font-medium capitalize">{v}</dd>
            </div>
          ))}
        </dl>
      </details>

      <p className="mt-6 flex gap-2 text-xs text-ink-muted">
        <Info className="h-4 w-4 shrink-0" aria-hidden="true" /> {result.disclaimer}
      </p>
      <p className="no-print mt-4 text-xs text-ink-muted">
        Need help reading this result? See <Link to="/how-it-works" className="text-brand-600 hover:underline">How It Works</Link>.
      </p>
    </div>
  )
}
