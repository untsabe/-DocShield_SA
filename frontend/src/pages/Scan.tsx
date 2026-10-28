import { ArrowRight, Camera, CircleCheck, CloudDownload, CloudUpload, FileQuestion, FileText, Link2, LoaderCircle, Search, TriangleAlert, X } from 'lucide-react'
import { useEffect, useRef, useState, type DragEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { LinkCheckPanel, LinkScanPanel } from '../components/LinkPanels'
import { TypePicker } from '../components/TypePicker'
import { ACCEPT_ATTR, analyseDocument, ApiError, checkLink, fileKind, getHealth, MAX_UPLOAD_MB, NeedsTypeError, scanLink } from '../lib/api'
import { saveToHistory } from '../lib/history'
import { useScan } from '../lib/scanContext'
import type { DocumentType, LinkCheckResult, LinkScanResult } from '../lib/types'

const TIPS = [
  'Upload the file exactly as you received it',
  'PDF or Word files let us check links and hidden text',
  'A clear, straight photo works for paper documents',
  'Don’t click links in it before scanning',
]
const LINK_STEPS = ['Checking the address', 'Downloading on our server', 'Checking where the link goes', 'Reading the document', 'Checking every link', 'Looking for hidden instructions']
const STEPS = ['Checking the file safely', 'Reading document text', 'Recognising the document type', 'Checking every link', 'Looking for hidden instructions', 'Checking for payment-fraud red flags']

export default function Scan() {
  const [mode, setMode] = useState<'file' | 'link'>('file')
  const [url, setUrl] = useState('')
  const [check, setCheck] = useState<LinkCheckResult | null>(null)
  const [linkResult, setLinkResult] = useState<LinkScanResult | null>(null)
  const [askType, setAskType] = useState<{ message: string; suggestions: DocumentType[] } | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [step, setStep] = useState(0)
  const [dragging, setDragging] = useState(false)
  const [ocrDown, setOcrDown] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const cameraInput = useRef<HTMLInputElement>(null)
  const abort = useRef<AbortController | null>(null)
  const { setScan } = useScan()
  const navigate = useNavigate()

  useEffect(() => {
    getHealth().then((h) => setOcrDown(!!h && !h.ocr_available))
    return () => {
      abort.current?.abort()
    }
  }, [])

  useEffect(() => {
    if (!preview) return
    return () => URL.revokeObjectURL(preview)
  }, [preview])

  function chooseFile(f: File | null) {
    setAskType(null)
    setFile(f)
    setPreview(f && fileKind(f) === 'image' ? URL.createObjectURL(f) : null)
  }

  useEffect(() => {
    if (!busy) return
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), mode === 'link' ? 1500 : 900)
    return () => clearInterval(t)
  }, [busy, mode])

  function pick(f: File | undefined | null) {
    setError(null)
    if (!f) return
    if (!fileKind(f)) {
      setError('Please upload a photo (JPG, PNG, WEBP, HEIC), a PDF or a Word (.docx) document.')
      return
    }
    if (f.size > MAX_UPLOAD_MB * 1024 * 1024) {
      setError(`This file is larger than ${MAX_UPLOAD_MB}MB. Please use a smaller file.`)
      return
    }
    chooseFile(f)
  }

  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragging(false)
    pick(e.dataTransfer.files?.[0])
  }

  function fail(e: unknown) {
    if (e instanceof NeedsTypeError) {
      setAskType({ message: e.message, suggestions: e.suggestions })
    } else if ((e as Error).name !== 'AbortError') {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
    }
  }

  function changeUrl(value: string) {
    setUrl(value)
    setCheck(null)
    setLinkResult(null)
    setAskType(null)
  }

  /** Stage 1: the address only; the link is never opened. */
  async function runCheck() {
    if (!url.trim() || !consent) return
    setBusy(true)
    setStep(0)
    setError(null)
    setLinkResult(null)
    abort.current = new AbortController()
    try {
      setCheck(await checkLink(url.trim(), consent, abort.current.signal))
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }

  /** Stage 2: our server downloads the link and scans what it finds. */
  async function runLinkScan(docType: DocumentType | 'auto' = 'auto') {
    if (!check?.can_fetch || !consent) return
    setBusy(true)
    setStep(1)
    setError(null)
    setAskType(null)
    abort.current = new AbortController()
    try {
      const r = await scanLink(check.url, docType, consent, abort.current.signal)
      if (r.outcome === 'document' && r.document) {
        setScan(r.document, null)
        saveToHistory(r.document)
        navigate('/results')
      } else {
        setLinkResult(r)
      }
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }

  async function submit(docType: DocumentType | 'auto' = 'auto') {
    if (mode === 'link') return check ? runLinkScan(docType) : runCheck()
    if (!file || !consent) return
    setStep(0)
    setBusy(true)
    setError(null)
    abort.current = new AbortController()
    try {
      const result = await analyseDocument(file, docType, consent, abort.current.signal)
      setScan(result, file)
      saveToHistory(result)
      navigate('/results')
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="bg-paper-50">
      <div className="container-page py-10 sm:py-14">
        <p className="eyebrow">Document Analysis</p>
        <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">Scan a Document</h1>
        <p className="mt-3 max-w-2xl text-ink-soft">
          Upload any invoice, supplier letter, contract or other document before you click a link or make a payment.
          We recognise what kind of document it is, check its links, hidden text and payment details, and give you a
          clear risk assessment.
        </p>

        {ocrDown && (
          <div className="mt-6 flex gap-3 rounded-xl border border-amber-100 bg-amber-50 p-4 text-sm text-amber-700" role="status">
            <TriangleAlert className="h-5 w-5 shrink-0" aria-hidden="true" />
            Text recognition (Tesseract OCR) is not installed on the server. Image checks will run, but document
            details can’t be read, so results will be limited to Amber or Red.
          </div>
        )}

        <div className="card mt-8 p-4 sm:p-8">
          {/* Choose: file or link */}
          <div className="mb-6 inline-flex flex-wrap rounded-xl bg-paper-50 p-1" role="tablist" aria-label="How did you receive the document?">
            {([['file', 'Upload a file', CloudUpload], ['link', 'Paste a download link', Link2]] as const).map(([m, label, Icon]) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={mode === m}
                onClick={() => {
                  setMode(m)
                  setError(null)
                  setAskType(null)
                }}
                className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${mode === m ? 'bg-white text-brand-600 shadow' : 'text-ink-muted hover:text-ink'}`}
              >
                <Icon className="h-4 w-4" aria-hidden="true" /> {label}
              </button>
            ))}
          </div>

          {mode === 'link' && (
            <div>
              <p className="text-sm font-semibold">1. Paste the link</p>
              <p className="mt-1 text-xs text-ink-muted">
                For emails that say “click here to download your invoice” instead of attaching it. Copy the link
                (right-click, then Copy link) without opening it. Google Drive, Google Docs, Dropbox, OneDrive and
                SharePoint links are supported.
              </p>
              <div className="mt-3 flex gap-2">
                <label className="sr-only" htmlFor="link-input">Download link</label>
                <input
                  id="link-input"
                  type="url"
                  inputMode="url"
                  autoComplete="off"
                  spellCheck={false}
                  maxLength={2048}
                  placeholder="https://…"
                  value={url}
                  onChange={(e) => changeUrl(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') runCheck()
                  }}
                  className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 font-mono text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                />
                {url && (
                  <button type="button" className="btn-secondary" onClick={() => changeUrl('')} aria-label="Clear link">
                    <X className="h-4 w-4" />
                  </button>
                )}
              </div>
              <ul className="mt-3 grid gap-2 text-xs text-ink-muted sm:grid-cols-2">
                <li className="flex gap-2">
                  <CircleCheck className="h-4 w-4 shrink-0 text-safe-600" aria-hidden="true" /> Step 1 checks the address without opening it.
                </li>
                <li className="flex gap-2">
                  <CircleCheck className="h-4 w-4 shrink-0 text-safe-600" aria-hidden="true" /> Step 2, only if you choose: our server downloads it. Your computer never opens it.
                </li>
              </ul>
            </div>
          )}

          {/* Upload */}
          <div hidden={mode !== 'file'}>
            <p className="text-sm font-semibold">1. Upload a document</p>
            <p className="mt-1 text-xs text-ink-muted">
              Invoices, supplier letters, contracts, payslips, bank statements and proof of address are recognised
              automatically.
            </p>
            <div className="mt-3 grid gap-4 lg:grid-cols-[1fr_260px]">
              <div
                onDragOver={(e) => {
                  e.preventDefault()
                  setDragging(true)
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={onDrop}
                className={`relative flex min-h-[260px] flex-col items-center justify-center rounded-2xl border-2 border-dashed p-6 text-center transition ${
                  dragging ? 'border-brand-600 bg-brand-50' : 'border-brand-200 bg-white'
                }`}
              >
                {file && !preview ? (
                  <div className="flex w-full flex-col items-center">
                    <FileText className="h-14 w-14 text-brand-600" aria-hidden="true" />
                    <div className="mt-3 flex items-center justify-center gap-2 text-sm">
                      <CircleCheck className="h-4 w-4 text-safe-600" aria-hidden="true" />
                      <span className="max-w-[16rem] truncate font-medium">{file.name}</span>
                      <span className="text-ink-muted">({(file.size / 1024 / 1024).toFixed(1)}MB)</span>
                      <button type="button" onClick={() => chooseFile(null)} className="rounded p-1 text-ink-muted hover:bg-slate-100" aria-label="Remove file">
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                    <p className="mt-1 text-xs text-ink-muted">
                      {fileKind(file) === 'pdf' ? 'PDF document' : 'Word document'}: checked for links, hidden text, macros and scripts
                    </p>
                  </div>
                ) : preview && file ? (
                  <div className="w-full">
                    <img src={preview} alt="Selected document preview" className="mx-auto max-h-56 rounded-lg object-contain shadow" />
                    <div className="mt-4 flex items-center justify-center gap-2 text-sm">
                      <CircleCheck className="h-4 w-4 text-safe-600" aria-hidden="true" />
                      <span className="max-w-[16rem] truncate font-medium">{file.name}</span>
                      <span className="text-ink-muted">({(file.size / 1024 / 1024).toFixed(1)}MB)</span>
                      <button type="button" onClick={() => chooseFile(null)} className="rounded p-1 text-ink-muted hover:bg-slate-100" aria-label="Remove file">
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <CloudUpload className="h-12 w-12 text-brand-600" aria-hidden="true" />
                    <p className="mt-3 text-lg font-semibold">
                      <span className="hidden sm:inline">Drag &amp; drop a photo or document</span>
                      <span className="sm:hidden">Tap to upload a photo or document</span>
                    </p>
                    <p className="text-sm text-ink-muted">or choose a file</p>
                    <p className="mt-2 text-xs text-ink-muted">
                      Photos (JPG, PNG, WEBP, HEIC), PDF or Word .docx (max {MAX_UPLOAD_MB}MB)
                    </p>
                  </>
                )}
                <div className="mt-5 flex flex-col gap-2 sm:flex-row">
                  <button type="button" className="btn-primary" onClick={() => fileInput.current?.click()}>
                    <CloudUpload className="h-4 w-4" aria-hidden="true" /> {file ? 'Choose another file' : 'Choose file'}
                  </button>
                  <button type="button" className="btn-secondary" onClick={() => cameraInput.current?.click()}>
                    <Camera className="h-4 w-4" aria-hidden="true" /> Use camera
                  </button>
                </div>
                <input
                  ref={fileInput}
                  type="file"
                  accept={ACCEPT_ATTR}
                  className="sr-only"
                  onChange={(e) => {
                    pick(e.target.files?.[0])
                    e.target.value = ''
                  }}
                />
                <input
                  ref={cameraInput}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  className="sr-only"
                  onChange={(e) => {
                    pick(e.target.files?.[0])
                    e.target.value = ''
                  }}
                />
              </div>
              <aside className="rounded-2xl bg-paper-50 p-5">
                <h2 className="text-sm font-semibold">Tips</h2>
                <ul className="mt-3 space-y-2.5 text-sm text-ink-soft">
                  {TIPS.map((t) => (
                    <li key={t} className="flex gap-2">
                      <CircleCheck className="h-4 w-4 shrink-0 text-safe-600" aria-hidden="true" /> {t}
                    </li>
                  ))}
                </ul>
              </aside>
            </div>
          </div>

          {/* Consent */}
          <p className="mt-8 text-sm font-semibold">2. Confirm and analyse</p>
          <label className="mt-3 flex cursor-pointer gap-3 rounded-xl border border-slate-200 p-4 text-sm">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-300 accent-brand-600"
            />
            <span className="text-ink-soft">
              I confirm that I am authorised to process this document and consent to it being analysed for document
              screening purposes, in line with the Protection of Personal Information Act (POPIA). The document is
              processed in memory and is not stored.{mode === 'link' ? ' For a link, our server downloads the address you paste.' : ''}{' '}
              <Link to="/privacy" className="font-medium text-brand-600 underline-offset-2 hover:underline">
                Learn how we protect your data.
              </Link>
            </span>
          </label>

          {error && (
            <div className="mt-4 flex gap-2 rounded-xl border border-danger-100 bg-danger-50 p-4 text-sm text-danger-700" role="alert">
              <TriangleAlert className="h-5 w-5 shrink-0" aria-hidden="true" /> {error}
            </div>
          )}

          {mode === 'link' && check && !linkResult && <LinkCheckPanel check={check} />}
          {mode === 'link' && linkResult && <LinkScanPanel result={linkResult} />}

          {askType && !busy && (
            <section className="mt-6 rounded-2xl border-2 border-brand-200 bg-brand-50/60 p-5" aria-labelledby="ask-type" role="status">
              <div className="flex items-start gap-3">
                <FileQuestion className="h-6 w-6 shrink-0 text-brand-600" aria-hidden="true" />
                <div>
                  <h2 id="ask-type" className="text-xl font-semibold">What kind of document is this?</h2>
                  <p className="mt-1 text-sm text-ink-soft">
                    {askType.message} Choose the closest match so the right checks run. If none fit, choose Other document.
                  </p>
                </div>
              </div>
              <div className="mt-5">
                <TypePicker suggestions={askType.suggestions} onPick={(t) => (mode === 'link' ? runLinkScan(t) : submit(t))} />
              </div>
            </section>
          )}

          {mode === 'file' ? (
            <>
              <button type="button" onClick={() => submit()} disabled={!file || !consent || busy} className="btn-primary mt-6 w-full py-4 text-base">
                {busy ? (
                  <>
                    <LoaderCircle className="h-5 w-5 animate-spin" aria-hidden="true" /> {STEPS[step]}…
                  </>
                ) : (
                  <>
                    Analyse Document <ArrowRight className="h-5 w-5" aria-hidden="true" />
                  </>
                )}
              </button>
              {(!file || !consent) && !busy && (
                <p className="mt-2 text-center text-xs text-ink-muted">
                  {!file ? 'Upload a document to continue.' : 'Tick the consent box to continue.'}
                </p>
              )}
            </>
          ) : linkResult ? (
            <button type="button" onClick={() => changeUrl('')} className="btn-secondary mt-6 w-full py-4 text-base">
              Check another link
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={() => submit()}
                disabled={!url.trim() || !consent || busy || (!!check && !check.can_fetch)}
                className="btn-primary mt-6 w-full py-4 text-base"
              >
                {busy ? (
                  <>
                    <LoaderCircle className="h-5 w-5 animate-spin" aria-hidden="true" /> {LINK_STEPS[Math.min(step, LINK_STEPS.length - 1)]}…
                  </>
                ) : check ? (
                  <>
                    <CloudDownload className="h-5 w-5" aria-hidden="true" /> Safely download and scan the document
                  </>
                ) : (
                  <>
                    <Search className="h-5 w-5" aria-hidden="true" /> Check link
                  </>
                )}
              </button>
              {!busy && (
                <p className="mt-2 text-center text-xs text-ink-muted">
                  {!url.trim()
                    ? 'Paste a link to continue.'
                    : !consent
                      ? 'Tick the consent box to continue.'
                      : check && !check.can_fetch
                        ? 'This link won’t be downloaded. Delete the message or ask the sender for an attachment.'
                        : check
                          ? 'Opening a link can tell the sender it was opened. Only continue if you need the document.'
                          : 'Checking the address doesn’t open the link.'}
                </p>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
